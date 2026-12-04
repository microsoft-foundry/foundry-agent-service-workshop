param searchLocation string
param accountName string
param projectName string
param searchServiceName string
param ownerToken string
param deploymentId string
param principalId string
param grantRoles string
param workspaceId string

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: accountName
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' existing = {
  parent: account
  name: projectName
}

resource search 'Microsoft.Search/searchServices@2025-05-01' = {
  name: searchServiceName
  location: searchLocation
  sku: {
    name: 'basic'
  }
  identity: {
    type: 'SystemAssigned'
  }
  tags: {
    'workshop-setup-owner': ownerToken
    'workshop-setup-run': deploymentId
  }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'Default'
    publicNetworkAccess: 'Enabled'
    disableLocalAuth: true
    semanticSearch: 'free'
  }
}

// Operation logs, including query text, for the Search service setup created.
resource searchAuditLogs 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = if (!empty(workspaceId)) {
  name: 'workshop-audit-logs'
  scope: search
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        category: 'OperationLogs'
        enabled: true
      }
    ]
  }
}

var searchContributorRole = '${subscription().id}/providers/Microsoft.Authorization/roleDefinitions/7ca78c08-252a-4471-8644-bb5ff32d4ba0'
var searchIndexContributorRole = '${subscription().id}/providers/Microsoft.Authorization/roleDefinitions/8ebe5a00-799e-43f5-93ac-243d3dce84a7'
var searchIndexReaderRole = '${subscription().id}/providers/Microsoft.Authorization/roleDefinitions/1407120a-92aa-4202-b7e9-c0e197c71c8f'
var openAIUserRole = '${subscription().id}/providers/Microsoft.Authorization/roleDefinitions/5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'

resource learnerSearchContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(search.id, principalId, searchContributorRole)
  scope: search
  properties: {
    roleDefinitionId: searchContributorRole
    principalId: principalId
    principalType: 'User'
  }
}

resource learnerSearchIndexContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(search.id, principalId, searchIndexContributorRole)
  scope: search
  properties: {
    roleDefinitionId: searchIndexContributorRole
    principalId: principalId
    principalType: 'User'
  }
}

resource learnerSearchIndexReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(search.id, principalId, searchIndexReaderRole)
  scope: search
  properties: {
    roleDefinitionId: searchIndexReaderRole
    principalId: principalId
    principalType: 'User'
  }
}

resource projectSearchIndexReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(search.id, project.id, searchIndexReaderRole)
  scope: search
  properties: {
    roleDefinitionId: searchIndexReaderRole
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource searchOpenAIUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(account.id, search.id, openAIUserRole)
  scope: account
  properties: {
    roleDefinitionId: openAIUserRole
    principalId: search.?identity.?principalId ?? ''
    principalType: 'ServicePrincipal'
  }
}

output serviceId string = search.id
output endpoint string = 'https://${search.name}.search.windows.net'
output principalId string = search.?identity.?principalId ?? ''
