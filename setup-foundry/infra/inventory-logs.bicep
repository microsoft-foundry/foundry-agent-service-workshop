param environmentName string
param workspaceId string
param logsDestination string

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' existing = {
  name: environmentName
}

resource logs 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = if (toLower(logsDestination) == 'azure-monitor') {
  name: 'workshop-inventory-logs'
  scope: environment
  properties: {
    workspaceId: workspaceId
    logs: [
      {
        category: 'ContainerAppConsoleLogs'
        enabled: true
      }
      {
        category: 'ContainerAppSystemLogs'
        enabled: true
      }
    ]
  }
}
