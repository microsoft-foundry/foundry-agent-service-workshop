extension microsoftGraphV1

param suffix string
param principalId string
@allowed([
  'http://localhost:5173'
  'https://localhost:5173'
])
param webChatOrigin string = 'http://localhost:5173'
param serviceManagementReference string = ''

// Microsoft Foundry uses the delegated scope exposed by this Microsoft API.
var foundryApiAppId = '18a66f5f-dbdf-4c17-9dd7-1634712a9cbe'
var foundryUserImpersonationScopeId = '1a7925b5-f871-417a-9b8b-303f9f29fa10'
// Trace annotations read the agent's span and write feedback as the signed-in user.
var logAnalyticsApiAppId = 'ca7f3f0b-7d91-482c-8e09-c5d840d0eac5'
var logAnalyticsDataReadScopeId = 'e8dac03d-d467-4a7e-9293-9cca7df08b31'
var azureMonitorApiAppId = 'e933bd07-d2ee-4f1d-933c-3752b819567b'
var azureMonitorIngestScopeId = '8a4fc8e7-d346-4d67-a1d3-e83b55cf3659'
var owners = {
  relationships: [
    principalId
  ]
}

resource app 'Microsoft.Graph/applications@v1.0' = {
  uniqueName: 'foundry-workshop-webchat-${suffix}'
  displayName: 'Foundry Workshop Web Chat (${suffix})'
  signInAudience: 'AzureADMyOrg'
  serviceManagementReference: empty(serviceManagementReference) ? null : serviceManagementReference
  owners: owners
  spa: {
    redirectUris: [
      '${webChatOrigin}/'
    ]
  }
  requiredResourceAccess: [
    {
      resourceAppId: foundryApiAppId
      resourceAccess: [
        {
          id: foundryUserImpersonationScopeId
          type: 'Scope'
        }
      ]
    }
    {
      resourceAppId: logAnalyticsApiAppId
      resourceAccess: [
        {
          id: logAnalyticsDataReadScopeId
          type: 'Scope'
        }
      ]
    }
    {
      resourceAppId: azureMonitorApiAppId
      resourceAccess: [
        {
          id: azureMonitorIngestScopeId
          type: 'Scope'
        }
      ]
    }
  ]
}

resource servicePrincipal 'Microsoft.Graph/servicePrincipals@v1.0' = {
  appId: app.appId
  owners: owners
}

output clientId string = app.appId
output origin string = webChatOrigin
