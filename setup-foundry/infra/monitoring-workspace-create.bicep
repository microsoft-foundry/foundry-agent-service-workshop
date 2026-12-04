param location string
param workspaceName string
param ownerToken string
param deploymentId string

@onlyIfNotExists()
resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: workspaceName
  location: location
  tags: {
    'workshop-setup-owner': ownerToken
    'workshop-setup-run': deploymentId
  }
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    // Resource-context access lets a role on Application Insights read traces,
    // so trace readers need no role on the whole workspace.
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
    }
  }
}

output resourceId string = workspace.id
