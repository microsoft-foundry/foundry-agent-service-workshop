targetScope = 'subscription'

@metadata({ azd: { type: 'location' } })
@allowed([
  'australiaeast'
  'brazilsouth'
  'canadacentral'
  'canadaeast'
  'centralus'
  'eastus'
  'eastus2'
  'francecentral'
  'germanywestcentral'
  'italynorth'
  'japaneast'
  'japanwest'
  'koreacentral'
  'northcentralus'
  'norwayeast'
  'polandcentral'
  'southafricanorth'
  'southcentralus'
  'southindia'
  'southeastasia'
  'spaincentral'
  'swedencentral'
  'switzerlandnorth'
  'switzerlandwest'
  'uaenorth'
  'uksouth'
  'ukwest'
  'westcentralus'
  'westeurope'
  'westus'
  'westus3'
])
param location string
param environmentName string
param principalId string
param grantRoles string = 'true'
param setupMode string = 'quick'
@allowed([
  'true'
  'false'
])
param deployInventoryApps string = 'true'
@allowed([
  'true'
  'false'
])
param deployWebChatAuth string = 'true'
@allowed([
  'http://localhost:5173'
  'https://localhost:5173'
])
param webChatOrigin string = 'http://localhost:5173'
param inventorySuffix string = '__auto__'
@description('Service management reference, such as a Service Tree ID, for tenants that require one on new app registrations. __none__ leaves it unset.')
param serviceManagementReference string = '__none__'
param resourceGroupNameOverride string = '__auto__'
param accountNameOverride string = '__auto__'
param projectNameOverride string = '__auto__'
param resourceNameId string = '__legacy__'
param resourceNameLabel string = '__auto__'
param modelName string = 'gpt-6-luna'
param modelDeploymentName string = 'gpt-6-luna'
param modelVersion string = '2026-09-22'
param modelSku string = 'GlobalStandard'
param modelCapacity string = '50'
@allowed([
  '__auto__'
  'australiaeast'
  'australiasoutheast'
  'brazilsouth'
  'canadacentral'
  'canadaeast'
  'centralindia'
  'centralus'
  'eastasia'
  'eastus'
  'eastus2'
  'francecentral'
  'germanywestcentral'
  'italynorth'
  'japaneast'
  'japanwest'
  'jioindiawest'
  'koreacentral'
  'koreasouth'
  'malaysiawest'
  'northcentralus'
  'northeurope'
  'polandcentral'
  'qatarcentral'
  'southafricanorth'
  'southcentralus'
  'southeastasia'
  'swedencentral'
  'switzerlandnorth'
  'switzerlandwest'
  'uaenorth'
  'uksouth'
  'ukwest'
  'westcentralus'
  'westeurope'
  'westus'
  'westus2'
  'westus3'
])
param searchLocation string = '__auto__'
@allowed([
  'text-embedding-3-small'
  'text-embedding-3-large'
])
param embeddingModelName string = 'text-embedding-3-small'
@allowed([
  '1'
])
param embeddingModelVersion string = '1'
param embeddingSku string = 'GlobalStandard'
param embeddingCapacity string = '50'
param embeddingDeploymentNameOverride string = '__auto__'
param reuseEmbeddingDeployment string = 'false'
param searchServiceNameOverride string = '__auto__'
param reuseSearchService string = 'false'
param logAnalyticsWorkspaceNameOverride string = '__auto__'
param reuseLogAnalyticsWorkspace string = 'false'
param applicationInsightsNameOverride string = '__auto__'
param reuseApplicationInsights string = 'false'
param ownerTokenOverride string = '__auto__'
param deploymentIdOverride string = '__auto__'
param reuseResourceGroup string = 'false'
param reuseFoundryProject string = 'false'

var resourceGroupName = resourceGroupNameOverride == '__auto__'
  ? (resourceNameId == '__legacy__'
    ? 'rg-${toLower(environmentName)}-${take(replace(toLower(principalId), '-', ''), 8)}'
    : 'rg-${resourceNameLabel}-${resourceNameId}')
  : resourceGroupNameOverride
var accountName = accountNameOverride == '__auto__'
  ? (resourceNameId == '__legacy__'
    ? 'fa${take(replace(toLower(subscription().subscriptionId), '-', ''), 24)}${take(replace(toLower(environmentName), '-', ''), 20)}${take(replace(toLower(principalId), '-', ''), 8)}'
    : 'aif-${resourceNameLabel}-${resourceNameId}')
  : accountNameOverride
var projectName = projectNameOverride == '__auto__'
  ? (resourceNameId == '__legacy__'
    ? 'project-${take(toLower(environmentName), 56)}'
    : 'proj-${resourceNameLabel}-${resourceNameId}')
  : projectNameOverride
var safeAccountName = replace(replace(toLower(accountName), '.', '-'), '_', '-')
var embeddingDeploymentName = embeddingDeploymentNameOverride == '__auto__'
  ? embeddingModelName
  : embeddingDeploymentNameOverride
var searchServiceName = searchServiceNameOverride == '__auto__'
  ? (resourceNameId == '__legacy__'
    ? '${take(safeAccountName, 53)}-search'
    : 'srch-${resourceNameLabel}-${resourceNameId}')
  : searchServiceNameOverride
var logAnalyticsWorkspaceName = logAnalyticsWorkspaceNameOverride == '__auto__'
  ? (resourceNameId == '__legacy__'
    ? take('${safeAccountName}-law', 63)
    : 'log-${resourceNameLabel}-${resourceNameId}')
  : logAnalyticsWorkspaceNameOverride
var applicationInsightsName = applicationInsightsNameOverride == '__auto__'
  ? (resourceNameId == '__legacy__'
    ? '${safeAccountName}-appi'
    : 'appin-${resourceNameLabel}-${resourceNameId}')
  : applicationInsightsNameOverride
var ownerToken = ownerTokenOverride == '__auto__'
  ? 'workshop-${take(replace(toLower(subscription().subscriptionId), '-', ''), 24)}-${toLower(environmentName)}-${take(replace(toLower(principalId), '-', ''), 8)}'
  : ownerTokenOverride
var deploymentId = deploymentIdOverride == '__auto__'
  ? uniqueString(subscription().id, environmentName, principalId)
  : deploymentIdOverride
var resolvedSearchLocation = searchLocation == '__auto__' ? location : searchLocation
var resolvedServiceManagementReference = serviceManagementReference == '__none__' ? '' : serviceManagementReference
var moduleSuffix = take(deploymentId, 32)
var webChatSuffix = uniqueString(tenant().tenantId, environmentName, principalId)

@onlyIfNotExists()
resource workshopGroup 'Microsoft.Resources/resourceGroups@2024-03-01' = if (reuseResourceGroup != 'true') {
  name: resourceGroupName
  location: location
  tags: {
    'workshop-setup-owner': ownerToken
    'workshop-setup-run': deploymentId
  }
}

module groupOwnership 'group-ownership.bicep' = {
  name: 'group-owner-${moduleSuffix}'
  params: {
    resourceGroupName: resourceGroupName
  }
  dependsOn: [
    workshopGroup
  ]
}

module foundation 'guarded-foundation.bicep' = {
  name: 'guarded-foundation-${moduleSuffix}'
  params: {
    resourceGroupName: resourceGroupName
    groupOwner: reuseResourceGroup == 'true' ? ownerToken : groupOwnership.outputs.owner
    location: location
    accountName: accountName
    projectName: projectName
    modelName: modelName
    modelDeploymentName: modelDeploymentName
    modelVersion: modelVersion
    modelSku: modelSku
    modelCapacity: modelCapacity
    searchLocation: resolvedSearchLocation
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
    reuseFoundryProject: reuseFoundryProject
    principalId: principalId
    grantRoles: grantRoles
    setupMode: setupMode
    deployInventoryApps: deployInventoryApps
    deployWebChatAuth: deployWebChatAuth
    webChatOrigin: webChatOrigin
    webChatSuffix: webChatSuffix
    inventorySuffix: inventorySuffix
    serviceManagementReference: resolvedServiceManagementReference
  }
}

output FOUNDRY_PROJECT_ENDPOINT string = foundation.outputs.projectEndpoint
output AZURE_AI_PROJECT_ID string = foundation.outputs.projectId
output FOUNDRY_MODEL string = modelDeploymentName
output AZURE_RESOURCE_GROUP string = resourceGroupName
output AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID string = foundation.outputs.projectIdentityPrincipalId
output AZURE_APPLICATION_INSIGHTS_RESOURCE_ID string = foundation.outputs.applicationInsightsResourceId
output AZURE_APPLICATION_INSIGHTS_APP_ID string = foundation.outputs.applicationInsightsAppId
output AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID string = foundation.outputs.logAnalyticsWorkspaceResourceId
output AZURE_MONITORING_CONNECTION_ID string = foundation.outputs.monitoringConnectionId
output AZURE_AI_SEARCH_SERVICE_ID string = foundation.outputs.searchServiceId
output AZURE_AI_SEARCH_ENDPOINT string = foundation.outputs.searchEndpoint
output AZURE_AI_SEARCH_PRINCIPAL_ID string = foundation.outputs.searchPrincipalId
output AZURE_AI_EMBEDDING_DEPLOYMENT string = foundation.outputs.embeddingDeployment
output AZURE_AI_MODEL_DEPLOYMENT_NAME string = modelDeploymentName
output LAB03_SEARCH_SERVICE_ID string = foundation.outputs.searchServiceId
output LAB03_EMBEDDING_DEPLOYMENT string = foundation.outputs.embeddingDeployment
output MEMORY_STORE_EMBEDDING_MODEL_DEPLOYMENT_NAME string = foundation.outputs.embeddingDeployment
output AZURE_CONTAINER_REGISTRY_ENDPOINT string = foundation.outputs.inventoryRegistryEndpoint
output WORKSHOP_INVENTORY_REGISTRY_ID string = foundation.outputs.inventoryRegistryId
output WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID string = foundation.outputs.inventoryIdentityPrincipalId
output SERVICE_INVENTORYAPI_RESOURCE_NAME string = foundation.outputs.inventoryApiName
output INVENTORY_API_URL string = foundation.outputs.inventoryApiUrl
output SERVICE_INVENTORYMCP_RESOURCE_NAME string = foundation.outputs.inventoryMcpName
output INVENTORY_MCP_URL string = foundation.outputs.inventoryMcpUrl
output INVENTORY_MCP_AUDIENCE string = foundation.outputs.inventoryMcpAudience
output INVENTORY_MCP_SP_ID string = foundation.outputs.inventoryMcpServicePrincipalId
output INVENTORY_MCP_READ_ROLE_ID string = foundation.outputs.inventoryMcpReadRoleId
output WEBCHAT_CLIENT_ID string = foundation.outputs.webChatClientId
output WEBCHAT_TENANT_ID string = tenant().tenantId
output WEBCHAT_ORIGIN string = foundation.outputs.webChatOrigin
