param location string
param accountName string
param projectName string
param logAnalyticsWorkspaceName string
param reuseLogAnalyticsWorkspace string
param applicationInsightsName string
param reuseApplicationInsights string
param ownerToken string
param deploymentId string
param principalId string
param grantRoles string

var moduleSuffix = take(deploymentId, 32)

module reusedWorkspace 'monitoring-workspace-existing.bicep' = if (reuseLogAnalyticsWorkspace == 'true') {
  name: 'workspace-existing-${moduleSuffix}'
  params: {
    workspaceName: logAnalyticsWorkspaceName
  }
}

module createdWorkspace 'monitoring-workspace-create.bicep' = if (reuseLogAnalyticsWorkspace != 'true') {
  name: 'workspace-create-${moduleSuffix}'
  params: {
    location: location
    workspaceName: logAnalyticsWorkspaceName
    ownerToken: ownerToken
    deploymentId: deploymentId
  }
}

var workspaceId = reuseLogAnalyticsWorkspace == 'true'
  ? (reusedWorkspace.?outputs.?resourceId ?? '')
  : (createdWorkspace.?outputs.?resourceId ?? '')

module reusedAppInsights 'monitoring-appinsights-existing.bicep' = if (reuseApplicationInsights == 'true') {
  name: 'appinsights-existing-${moduleSuffix}'
  params: {
    accountName: accountName
    projectName: projectName
    applicationInsightsName: applicationInsightsName
    ownerToken: ownerToken
    deploymentId: deploymentId
  }
}

module createdAppInsights 'monitoring-appinsights-create.bicep' = if (reuseApplicationInsights != 'true') {
  name: 'appinsights-create-${moduleSuffix}'
  params: {
    location: location
    accountName: accountName
    projectName: projectName
    applicationInsightsName: applicationInsightsName
    workspaceId: workspaceId
    ownerToken: ownerToken
    deploymentId: deploymentId
    principalId: principalId
    grantRoles: grantRoles
  }
}

output AZURE_APPLICATION_INSIGHTS_RESOURCE_ID string = reuseApplicationInsights == 'true'
  ? (reusedAppInsights.?outputs.?resourceId ?? '')
  : (createdAppInsights.?outputs.?resourceId ?? '')
output AZURE_APPLICATION_INSIGHTS_APP_ID string = reuseApplicationInsights == 'true'
  ? (reusedAppInsights.?outputs.?appId ?? '')
  : (createdAppInsights.?outputs.?appId ?? '')
output AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID string = workspaceId
output AZURE_MONITORING_CONNECTION_ID string = reuseApplicationInsights == 'true'
  ? (reusedAppInsights.?outputs.?connectionId ?? '')
  : (createdAppInsights.?outputs.?connectionId ?? '')
