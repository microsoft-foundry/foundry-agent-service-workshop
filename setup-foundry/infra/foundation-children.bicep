param accountName string
param accountOwner string
param location string
param projectName string
param modelName string
param modelDeploymentName string
param modelVersion string
param modelSku string
param modelCapacity int
param searchLocation string
param embeddingModelName string
param embeddingModelVersion string
param embeddingSku string
param embeddingCapacity int
param embeddingDeploymentName string
param reuseEmbeddingDeployment string
param searchServiceName string
param reuseSearchService string
param logAnalyticsWorkspaceName string
param reuseLogAnalyticsWorkspace string
param applicationInsightsName string
param reuseApplicationInsights string
param ownerToken string
param deploymentId string
param principalId string
param grantRoles string
param reuseFoundryProject string
var moduleSuffix = take(deploymentId, 32)

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: accountName
}

@onlyIfNotExists()
resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = if (accountOwner == ownerToken) {
  parent: account
  name: projectName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  tags: {
    'workshop-setup-owner': ownerToken
    'workshop-setup-run': deploymentId
  }
  properties: {
    displayName: projectName
  }
  // The account rejects concurrent project and model deployment writes.
  dependsOn: [
    deployment
  ]
}

@onlyIfNotExists()
resource deployment 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = if (accountOwner == ownerToken) {
  parent: account
  name: modelDeploymentName
  sku: {
    name: modelSku
    capacity: modelCapacity
  }
  tags: {
    'workshop-setup-owner': ownerToken
    'workshop-setup-run': deploymentId
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
  }
}

var foundryUserRole = '${subscription().id}/providers/Microsoft.Authorization/roleDefinitions/53ca6127-db72-4b80-b1b0-d745d6d5456d'
var openAIUserRole = '${subscription().id}/providers/Microsoft.Authorization/roleDefinitions/5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'

resource learnerFoundryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(account.id, principalId, foundryUserRole)
  scope: account
  properties: {
    roleDefinitionId: foundryUserRole
    principalId: principalId
    principalType: 'User'
  }
}

resource projectFoundryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true' && accountOwner == ownerToken) {
  name: guid(account.id, project.id, foundryUserRole)
  scope: account
  properties: {
    roleDefinitionId: foundryUserRole
    principalId: project.?identity.?principalId ?? ''
    principalType: 'ServicePrincipal'
  }
}

resource learnerProjectOpenAIUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true' && accountOwner == ownerToken) {
  name: guid(project.id, principalId, openAIUserRole)
  scope: project
  properties: {
    roleDefinitionId: openAIUserRole
    principalId: principalId
    principalType: 'User'
  }
}

var projectManagerRole = '${subscription().id}/providers/Microsoft.Authorization/roleDefinitions/eadc314b-1a2d-4efa-be10-5d325db5065e'

// Deploying the hosted agent from source (Lab 01.2) needs Foundry Project Manager on the project.
resource learnerProjectManager 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true' && accountOwner == ownerToken) {
  name: guid(project.id, principalId, projectManagerRole)
  scope: project
  properties: {
    roleDefinitionId: projectManagerRole
    principalId: principalId
    principalType: 'User'
  }
}

module monitoring 'monitoring.bicep' = if (accountOwner == ownerToken) {
  name: 'monitoring-${moduleSuffix}'
  params: {
    location: location
    accountName: accountName
    projectName: projectName
    ownerToken: ownerToken
    deploymentId: deploymentId
    principalId: principalId
    grantRoles: grantRoles
    logAnalyticsWorkspaceName: logAnalyticsWorkspaceName
    reuseLogAnalyticsWorkspace: reuseLogAnalyticsWorkspace
    applicationInsightsName: applicationInsightsName
    reuseApplicationInsights: reuseApplicationInsights
  }
  dependsOn: [
    project
  ]
}

module knowledge 'knowledge.bicep' = if (accountOwner == ownerToken) {
  name: 'knowledge-${moduleSuffix}'
  params: {
    searchLocation: searchLocation
    accountName: accountName
    projectName: projectName
    embeddingModelName: embeddingModelName
    embeddingModelVersion: embeddingModelVersion
    embeddingDeploymentName: embeddingDeploymentName
    reuseEmbeddingDeployment: reuseEmbeddingDeployment
    searchServiceName: searchServiceName
    reuseSearchService: reuseSearchService
    embeddingSku: embeddingSku
    embeddingCapacity: embeddingCapacity
    ownerToken: ownerToken
    deploymentId: deploymentId
    principalId: principalId
    grantRoles: grantRoles
    workspaceId: monitoring.?outputs.AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID ?? ''
  }
  // The account rejects concurrent writes (RequestConflict), so the embedding
  // deployment waits for the project, its connection, and the chat deployment.
  // The workspace ID above already makes it wait for monitoring.
  dependsOn: [
    project
    deployment
  ]
}

// Audit and request logs for an account that setup created. A reused account
// keeps its owner's log settings. It waits for the account's other child
// writes, which the account can't take concurrently.
resource accountAuditLogs 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = if (accountOwner == ownerToken && reuseFoundryProject != 'true') {
  name: 'workshop-audit-logs'
  scope: account
  properties: {
    workspaceId: monitoring.?outputs.AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID ?? ''
    logs: [
      {
        category: 'Audit'
        enabled: true
      }
      {
        category: 'RequestResponse'
        enabled: true
      }
    ]
  }
  dependsOn: [
    knowledge
  ]
}

output projectEndpoint string = project.?properties.?endpoints[?'AI Foundry API'] ?? ''
output projectId string = accountOwner == ownerToken ? project.id : ''
output projectIdentityPrincipalId string = accountOwner == ownerToken ? (project.?identity.?principalId ?? '') : ''
output applicationInsightsResourceId string = monitoring.?outputs.AZURE_APPLICATION_INSIGHTS_RESOURCE_ID ?? ''
output applicationInsightsAppId string = monitoring.?outputs.AZURE_APPLICATION_INSIGHTS_APP_ID ?? ''
output logAnalyticsWorkspaceResourceId string = monitoring.?outputs.AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID ?? ''
output monitoringConnectionId string = monitoring.?outputs.AZURE_MONITORING_CONNECTION_ID ?? ''
output searchServiceId string = knowledge.?outputs.AZURE_AI_SEARCH_SERVICE_ID ?? ''
output searchEndpoint string = knowledge.?outputs.AZURE_AI_SEARCH_ENDPOINT ?? ''
output searchPrincipalId string = knowledge.?outputs.AZURE_AI_SEARCH_PRINCIPAL_ID ?? ''
output embeddingDeployment string = knowledge.?outputs.AZURE_AI_EMBEDDING_DEPLOYMENT ?? ''
