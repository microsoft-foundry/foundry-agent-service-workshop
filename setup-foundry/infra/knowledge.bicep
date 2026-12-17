param searchLocation string
param accountName string
param projectName string
param embeddingModelName string
param embeddingModelVersion string
param embeddingDeploymentName string
param reuseEmbeddingDeployment string
param embeddingSku string
param embeddingCapacity int
param searchServiceName string
param reuseSearchService string
param ownerToken string
param deploymentId string
param principalId string
param grantRoles string
param workspaceId string

var moduleSuffix = take(deploymentId, 32)

module reusedEmbedding 'knowledge-embedding-existing.bicep' = if (reuseEmbeddingDeployment == 'true') {
  name: 'embedding-existing-${moduleSuffix}'
  params: {
    accountName: accountName
    embeddingDeploymentName: embeddingDeploymentName
  }
}

module createdEmbedding 'knowledge-embedding-create.bicep' = if (reuseEmbeddingDeployment != 'true') {
  name: 'embedding-create-${moduleSuffix}'
  params: {
    accountName: accountName
    embeddingModelName: embeddingModelName
    embeddingModelVersion: embeddingModelVersion
    embeddingDeploymentName: embeddingDeploymentName
    embeddingSku: embeddingSku
    embeddingCapacity: embeddingCapacity
    ownerToken: ownerToken
    deploymentId: deploymentId
  }
}

module reusedSearch 'knowledge-search-existing.bicep' = if (reuseSearchService == 'true') {
  name: 'search-existing-${moduleSuffix}'
  params: {
    searchServiceName: searchServiceName
  }
}

module createdSearch 'knowledge-search-create.bicep' = if (reuseSearchService != 'true') {
  name: 'search-create-${moduleSuffix}'
  params: {
    searchLocation: searchLocation
    accountName: accountName
    projectName: projectName
    searchServiceName: searchServiceName
    ownerToken: ownerToken
    deploymentId: deploymentId
    principalId: principalId
    grantRoles: grantRoles
    workspaceId: workspaceId
  }
}

var searchServiceId = reuseSearchService == 'true'
  ? (reusedSearch.?outputs.?serviceId ?? '')
  : (createdSearch.?outputs.?serviceId ?? '')
var searchEndpoint = reuseSearchService == 'true'
  ? (reusedSearch.?outputs.?endpoint ?? '')
  : (createdSearch.?outputs.?endpoint ?? '')

// Waits for the embedding deployment, because the account rejects concurrent child writes.
module searchConnection 'knowledge-search-connection.bicep' = {
  name: 'search-connection-${moduleSuffix}'
  params: {
    accountName: accountName
    projectName: projectName
    searchServiceId: searchServiceId
    searchEndpoint: searchEndpoint
    ownerToken: ownerToken
    deploymentId: deploymentId
  }
  dependsOn: [
    reusedEmbedding
    createdEmbedding
  ]
}

output AZURE_AI_SEARCH_SERVICE_ID string = reuseSearchService == 'true'
  ? (reusedSearch.?outputs.?serviceId ?? '')
  : (createdSearch.?outputs.?serviceId ?? '')
output AZURE_AI_SEARCH_ENDPOINT string = reuseSearchService == 'true'
  ? (reusedSearch.?outputs.?endpoint ?? '')
  : (createdSearch.?outputs.?endpoint ?? '')
output AZURE_AI_SEARCH_PRINCIPAL_ID string = reuseSearchService == 'true'
  ? (reusedSearch.?outputs.?principalId ?? '')
  : (createdSearch.?outputs.?principalId ?? '')
output AZURE_AI_EMBEDDING_DEPLOYMENT string = reuseEmbeddingDeployment == 'true'
  ? (reusedEmbedding.?outputs.?deploymentName ?? '')
  : (createdEmbedding.?outputs.?deploymentName ?? '')
