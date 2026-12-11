extension microsoftGraphV1

param suffix string
// Some tenants, such as Microsoft's, reject new app registrations without one.
param serviceManagementReference string = ''

// Fixed IDs keep role assignments valid when setup runs again.
var readRoleId = '6f1c1b0e-6b8a-4c55-9a3e-6d0b7f6c2a41'
var scopeId = '0b3f9c7e-2d4a-4e8b-8f61-4a5c2e9d7b13'
var azureCliAppId = '04b07795-8ddb-461a-bbee-02f9e1bf7b46'
var identifierUri = 'api://${tenant().tenantId}/street-archive-inventory-${suffix}'
// Owners can assign the app's roles without an Entra admin role.
var owners = {
  relationships: [
    deployer().objectId
  ]
}
var api = {
  requestedAccessTokenVersion: 2
  oauth2PermissionScopes: [
    {
      id: scopeId
      value: 'user_impersonation'
      type: 'User'
      isEnabled: true
      adminConsentDisplayName: 'Access the inventory MCP server'
      adminConsentDescription: 'Lets the app call the inventory MCP server for the signed-in user.'
      userConsentDisplayName: 'Access the inventory MCP server'
      userConsentDescription: 'Lets the app call the inventory MCP server for you.'
    }
  ]
  preAuthorizedApplications: [
    {
      appId: azureCliAppId
      delegatedPermissionIds: [
        scopeId
      ]
    }
  ]
}
var appRoles = [
  {
    id: readRoleId
    value: 'Inventory.Read'
    displayName: 'Read inventory'
    description: 'Search products and read stock levels through the inventory MCP server.'
    allowedMemberTypes: [
      'User'
      'Application'
    ]
    isEnabled: true
  }
]
var appUniqueName = 'street-archive-inventory-${suffix}'
var appDisplayName = 'Street Archive Inventory MCP (${suffix})'

resource appWithoutReference 'Microsoft.Graph/applications@v1.0' = if (empty(serviceManagementReference)) {
  uniqueName: appUniqueName
  displayName: appDisplayName
  signInAudience: 'AzureADMyOrg'
  owners: owners
  identifierUris: [
    identifierUri
  ]
  api: api
  appRoles: appRoles
}

resource appWithReference 'Microsoft.Graph/applications@v1.0' = if (!empty(serviceManagementReference)) {
  uniqueName: appUniqueName
  displayName: appDisplayName
  signInAudience: 'AzureADMyOrg'
  serviceManagementReference: serviceManagementReference
  owners: owners
  identifierUris: [
    identifierUri
  ]
  api: api
  appRoles: appRoles
}

var registeredAppId = empty(serviceManagementReference)
  ? (appWithoutReference.?appId ?? '')
  : (appWithReference.?appId ?? '')

resource servicePrincipalWithoutReference 'Microsoft.Graph/servicePrincipals@v1.0' = if (empty(serviceManagementReference)) {
  appId: appWithoutReference!.appId
  appRoleAssignmentRequired: true
  owners: owners
}

resource servicePrincipalWithReference 'Microsoft.Graph/servicePrincipals@v1.0' = if (!empty(serviceManagementReference)) {
  appId: appWithReference!.appId
  appRoleAssignmentRequired: true
  owners: owners
}

var registeredServicePrincipalId = empty(serviceManagementReference)
  ? (servicePrincipalWithoutReference.?id ?? '')
  : (servicePrincipalWithReference.?id ?? '')

output clientId string = registeredAppId
output azureCliClientId string = azureCliAppId
output identifierUri string = identifierUri
output servicePrincipalId string = registeredServicePrincipalId
output readRoleId string = readRoleId
