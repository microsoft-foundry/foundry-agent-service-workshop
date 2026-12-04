// Keyless project connections behind the shopping assistant Toolbox (Lab 03.4).
// The setup hook adds the inventory API connection, because its key lives in the Container App.
param accountName string
param projectName string
param searchEndpoint string
param knowledgeBaseName string = 'refund-policies'
param mcpUrl string
param mcpAudience string
param ownerToken string
param deploymentId string

var setupMetadata = {
  WorkshopSetupOwner: ownerToken
  WorkshopSetupRun: deploymentId
}

resource account 'Microsoft.CognitiveServices/accounts@2025-09-01' existing = {
  name: accountName
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-09-01' existing = {
  parent: account
  name: projectName
}

// The project identity already reads the Search index (Search Index Data Reader).
resource policies 'Microsoft.CognitiveServices/accounts/projects/connections@2025-09-01' = {
  parent: project
  name: 'refund-policies-kb'
  properties: {
    category: 'RemoteTool'
    target: '${searchEndpoint}/knowledgebases/${knowledgeBaseName}/mcp?api-version=2026-11-01-preview'
    #disable-next-line BCP036
    authType: 'ProjectManagedIdentity'
    #disable-next-line BCP037
    audience: 'https://search.azure.com/'
    isSharedToAll: true
    metadata: union(setupMetadata, { ApiType: 'Azure' })
  }
}

// The Toolbox calls the MCP server as the project, which setup grants Inventory.Read.
resource inventoryMcp 'Microsoft.CognitiveServices/accounts/projects/connections@2025-09-01' = {
  parent: project
  name: 'inventory-mcp'
  properties: {
    category: 'RemoteTool'
    target: '${mcpUrl}/mcp'
    #disable-next-line BCP036
    authType: 'ProjectManagedIdentity'
    #disable-next-line BCP037
    audience: mcpAudience
    isSharedToAll: true
    metadata: setupMetadata
  }
}

output policiesConnectionName string = policies.name
output inventoryMcpConnectionName string = inventoryMcp.name
