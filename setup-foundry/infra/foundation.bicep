param location string
param accountName string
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
param reuseFoundryProject string
param principalId string
param grantRoles string
var moduleSuffix = take(deploymentId, 32)

@onlyIfNotExists()
resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: accountName
  location: location
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  tags: {
    'workshop-setup-owner': ownerToken
    'workshop-setup-run': deploymentId
  }
  properties: {
    allowProjectManagement: true
    customSubDomainName: accountName
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

module accountOwnership 'account-ownership.bicep' = {
  name: 'account-owner-${moduleSuffix}'
  params: {
    accountName: accountName
  }
  dependsOn: [
    account
  ]
}

module children 'foundation-children.bicep' = {
  name: 'foundation-children-${moduleSuffix}'
  params: {
    accountName: accountName
    accountOwner: reuseFoundryProject == 'true' ? ownerToken : accountOwnership.outputs.owner
    location: location
    projectName: projectName
    modelName: modelName
    modelDeploymentName: modelDeploymentName
    modelVersion: modelVersion
    modelSku: modelSku
    modelCapacity: modelCapacity
    searchLocation: searchLocation
    embeddingModelName: embeddingModelName
    embeddingModelVersion: embeddingModelVersion
    embeddingSku: embeddingSku
    embeddingCapacity: embeddingCapacity
    embeddingDeploymentName: embeddingDeploymentName
    reuseEmbeddingDeployment: reuseEmbeddingDeployment
    searchServiceName: searchServiceName
    reuseSearchService: reuseSearchService
    logAnalyticsWorkspaceName: logAnalyticsWorkspaceName
    reuseLogAnalyticsWorkspace: reuseLogAnalyticsWorkspace
    applicationInsightsName: applicationInsightsName
    reuseApplicationInsights: reuseApplicationInsights
    ownerToken: ownerToken
    deploymentId: deploymentId
    principalId: principalId
    grantRoles: grantRoles
    reuseFoundryProject: reuseFoundryProject
  }
}

output projectEndpoint string = children.outputs.projectEndpoint
output projectId string = children.outputs.projectId
output projectIdentityPrincipalId string = children.outputs.projectIdentityPrincipalId
output applicationInsightsResourceId string = children.outputs.applicationInsightsResourceId
output applicationInsightsAppId string = children.outputs.applicationInsightsAppId
output logAnalyticsWorkspaceResourceId string = children.outputs.logAnalyticsWorkspaceResourceId
output monitoringConnectionId string = children.outputs.monitoringConnectionId
output searchServiceId string = children.outputs.searchServiceId
output searchEndpoint string = children.outputs.searchEndpoint
output searchPrincipalId string = children.outputs.searchPrincipalId
output embeddingDeployment string = children.outputs.embeddingDeployment
