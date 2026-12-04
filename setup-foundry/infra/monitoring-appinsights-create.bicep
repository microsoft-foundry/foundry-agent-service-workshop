param location string
param accountName string
param projectName string
param applicationInsightsName string
param workspaceId string
param ownerToken string
param deploymentId string
param principalId string
param grantRoles string

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: applicationInsightsName
  location: location
  kind: 'web'
  tags: {
    'workshop-setup-owner': ownerToken
    'workshop-setup-run': deploymentId
  }
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: workspaceId
    DisableLocalAuth: true
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: accountName
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' existing = {
  parent: account
  name: projectName
}

var monitoringMetricsPublisherRole = '${subscription().id}/providers/Microsoft.Authorization/roleDefinitions/3913510d-42f4-4e42-8a64-420c390055eb'
var logAnalyticsReaderRole = '${subscription().id}/providers/Microsoft.Authorization/roleDefinitions/73c42c96-874c-492b-b04d-ab87d138a893'

resource projectMonitoringMetricsPublisher 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(appInsights.id, project.id, monitoringMetricsPublisherRole)
  scope: appInsights
  properties: {
    roleDefinitionId: monitoringMetricsPublisherRole
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource learnerAppInsightsReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(appInsights.id, principalId, logAnalyticsReaderRole)
  scope: appInsights
  properties: {
    roleDefinitionId: logAnalyticsReaderRole
    principalId: principalId
    principalType: 'User'
  }
}

// Human reviews (Lab 02.1) are written to Application Insights with the learner's Entra sign-in.
resource learnerMonitoringMetricsPublisher 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(appInsights.id, principalId, monitoringMetricsPublisherRole)
  scope: appInsights
  properties: {
    roleDefinitionId: monitoringMetricsPublisherRole
    principalId: principalId
    principalType: 'User'
  }
}

@onlyIfNotExists()
resource appInsightsConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-09-01' = {
  parent: project
  name: 'workshop-monitoring'
  properties: {
    category: 'AppInsights'
    target: appInsights.id
    #disable-next-line BCP036
    authType: 'ProjectManagedIdentity'
    isSharedToAll: true
    metadata: {
      ApiType: 'Azure'
      ResourceId: appInsights.id
      ApplicationInsightsConnectionString: appInsights.properties.ConnectionString
      WorkshopSetupOwner: ownerToken
      WorkshopSetupRun: deploymentId
    }
  }
}

output resourceId string = appInsights.id
output appId string = appInsights.properties.AppId
output connectionId string = appInsightsConnection.id
