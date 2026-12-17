// Keyless Azure AI Search connection for the agent editor's Knowledge > Connect to Foundry IQ.
// The project identity already has Search Index Data Reader on the service.
param accountName string
param projectName string
param searchServiceId string
param searchEndpoint string
param ownerToken string
param deploymentId string

resource account 'Microsoft.CognitiveServices/accounts@2025-09-01' existing = {
  name: accountName
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-09-01' existing = {
  parent: account
  name: projectName
}

@onlyIfNotExists()
resource searchConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-09-01' = {
  parent: project
  name: 'workshop-search'
  properties: {
    category: 'CognitiveSearch'
    target: searchEndpoint
    authType: 'AAD'
    isSharedToAll: true
    metadata: {
      ApiType: 'Azure'
      ResourceId: searchServiceId
      WorkshopSetupOwner: ownerToken
      WorkshopSetupRun: deploymentId
    }
  }
}

output connectionName string = searchConnection.name
