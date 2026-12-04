param accountName string
param projectName string
param applicationInsightsName string
param ownerToken string
param deploymentId string

resource appInsights 'Microsoft.Insights/components@2020-02-02' existing = {
  name: applicationInsightsName
}

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: accountName
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' existing = {
  parent: account
  name: projectName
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
