targetScope = 'subscription'

param resourceGroupName string
param groupOwner string
param location string
param accountName string
param projectName string
param modelName string
param modelDeploymentName string
param modelVersion string
param modelSku string
param modelCapacity string
param searchLocation string
param embeddingModelName string
param embeddingModelVersion string
param embeddingSku string
param embeddingCapacity string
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
param setupMode string
param deployInventoryApps string
param deployWebChatAuth string
@allowed([
  'http://localhost:5173'
  'https://localhost:5173'
])
param webChatOrigin string = 'http://localhost:5173'
param webChatSuffix string
param inventorySuffix string
param serviceManagementReference string = ''
var moduleSuffix = take(deploymentId, 32)
var resolvedInventorySuffix = inventorySuffix == '__auto__'
  ? uniqueString(subscriptionResourceId('Microsoft.Resources/resourceGroups', resourceGroupName))
  : inventorySuffix

module inventoryEntra 'inventory-entra.bicep' = if (groupOwner == ownerToken && setupMode != 'advanced' && deployInventoryApps == 'true') {
  name: 'inventory-entra-${moduleSuffix}'
  scope: resourceGroup(resourceGroupName)
  params: {
    suffix: resolvedInventorySuffix
    serviceManagementReference: serviceManagementReference
  }
}

module webChatAuth 'webchat-entra.bicep' = if (groupOwner == ownerToken && setupMode != 'advanced' && deployWebChatAuth == 'true') {
  name: 'webchat-entra-${moduleSuffix}'
  scope: resourceGroup(resourceGroupName)
  params: {
    suffix: webChatSuffix
    principalId: principalId
    webChatOrigin: webChatOrigin
    serviceManagementReference: serviceManagementReference
  }
}

module foundation 'foundation.bicep' = if (groupOwner == ownerToken) {
  name: 'foundation-${moduleSuffix}'
  scope: resourceGroup(resourceGroupName)
  params: {
    location: location
    accountName: accountName
    projectName: projectName
    modelName: modelName
    modelDeploymentName: modelDeploymentName
    modelVersion: modelVersion
    modelSku: modelSku
    modelCapacity: int(modelCapacity)
    searchLocation: searchLocation
    embeddingModelName: embeddingModelName
    embeddingModelVersion: embeddingModelVersion
    embeddingSku: embeddingSku
    embeddingCapacity: int(embeddingCapacity)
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
    reuseFoundryProject: reuseFoundryProject
    principalId: principalId
    grantRoles: grantRoles
  }
  dependsOn: [
    inventoryEntra
    webChatAuth
  ]
}

module inventory 'inventory.bicep' = if (groupOwner == ownerToken && setupMode != 'advanced' && deployInventoryApps == 'true') {
  name: 'inventory-${moduleSuffix}'
  scope: resourceGroup(resourceGroupName)
  params: {
    location: location
    workspaceName: logAnalyticsWorkspaceName
    ownerToken: ownerToken
    deploymentId: deploymentId
    grantRoles: grantRoles
    suffixOverride: inventorySuffix
    entraClientId: inventoryEntra.?outputs.clientId ?? ''
    azureCliClientId: inventoryEntra.?outputs.azureCliClientId ?? ''
    entraIdentifierUri: inventoryEntra.?outputs.identifierUri ?? ''
    entraServicePrincipalId: inventoryEntra.?outputs.servicePrincipalId ?? ''
    entraReadRoleId: inventoryEntra.?outputs.readRoleId ?? ''
  }
  dependsOn: [
    foundation
  ]
}

module toolboxConnections 'toolbox-connections.bicep' = if (groupOwner == ownerToken && setupMode != 'advanced' && deployInventoryApps == 'true') {
  name: 'toolbox-connections-${moduleSuffix}'
  scope: resourceGroup(resourceGroupName)
  params: {
    accountName: accountName
    projectName: projectName
    searchEndpoint: foundation.?outputs.searchEndpoint ?? ''
    mcpUrl: inventory.?outputs.mcpUrl ?? ''
    mcpAudience: inventory.?outputs.mcpAudience ?? ''
    ownerToken: ownerToken
    deploymentId: deploymentId
  }
}

output projectEndpoint string = foundation.?outputs.projectEndpoint ?? ''
output projectId string = foundation.?outputs.projectId ?? ''
output projectIdentityPrincipalId string = foundation.?outputs.projectIdentityPrincipalId ?? ''
output applicationInsightsResourceId string = foundation.?outputs.applicationInsightsResourceId ?? ''
output applicationInsightsAppId string = foundation.?outputs.applicationInsightsAppId ?? ''
output logAnalyticsWorkspaceResourceId string = foundation.?outputs.logAnalyticsWorkspaceResourceId ?? ''
output monitoringConnectionId string = foundation.?outputs.monitoringConnectionId ?? ''
output searchServiceId string = foundation.?outputs.searchServiceId ?? ''
output searchEndpoint string = foundation.?outputs.searchEndpoint ?? ''
output searchPrincipalId string = foundation.?outputs.searchPrincipalId ?? ''
output embeddingDeployment string = foundation.?outputs.embeddingDeployment ?? ''
output inventoryRegistryEndpoint string = inventory.?outputs.registryEndpoint ?? ''
output inventoryRegistryId string = inventory.?outputs.registryId ?? ''
output inventoryIdentityPrincipalId string = inventory.?outputs.identityPrincipalId ?? ''
output inventoryApiName string = inventory.?outputs.apiName ?? ''
output inventoryApiUrl string = inventory.?outputs.apiUrl ?? ''
output inventoryMcpName string = inventory.?outputs.mcpName ?? ''
output inventoryMcpUrl string = inventory.?outputs.mcpUrl ?? ''
output inventoryMcpAudience string = inventory.?outputs.mcpAudience ?? ''
output inventoryMcpServicePrincipalId string = inventory.?outputs.mcpServicePrincipalId ?? ''
output inventoryMcpReadRoleId string = inventory.?outputs.mcpReadRoleId ?? ''
output webChatClientId string = webChatAuth.?outputs.clientId ?? ''
output webChatOrigin string = webChatAuth.?outputs.origin ?? ''
