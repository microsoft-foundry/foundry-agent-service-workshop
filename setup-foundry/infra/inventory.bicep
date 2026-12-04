param location string
param workspaceName string
param ownerToken string
param deploymentId string
param grantRoles string
@minLength(3)
@maxLength(13)
param suffixOverride string = '__auto__'
param serviceManagementReference string = ''
@secure()
param apiKey string = newGuid()

var suffix = suffixOverride == '__auto__' ? uniqueString(resourceGroup().id) : suffixOverride
var acrPullRoleId = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  '7f951dda-4ed3-4680-a7ca-43fe172d538d'
)
var tags = {
  'workshop-setup-owner': ownerToken
  'workshop-setup-run': deploymentId
}

@onlyIfNotExists()
resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: 'cr${suffix}'
  location: location
  tags: tags
  sku: { name: 'Basic' }
  properties: {
    adminUserEnabled: false
    publicNetworkAccess: 'Enabled'
  }
}

@onlyIfNotExists()
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-inventory-${suffix}'
  location: location
  tags: tags
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (toLower(grantRoles) == 'true') {
  name: guid(registry.id, identity.id, acrPullRoleId)
  scope: registry
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: acrPullRoleId
  }
}

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: workspaceName
}

@onlyIfNotExists()
resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-${suffix}'
  location: location
  tags: tags
  properties: {
    // Azure Monitor routing sends logs through the diagnostic setting below,
    // so the environment never holds the workspace's shared key.
    appLogsConfiguration: {
      destination: 'azure-monitor'
    }
  }
}

// An environment from an older setup keeps its Log Analytics routing, so the
// module adds the diagnostic setting only when the live environment uses
// Azure Monitor.
module environmentLogs 'inventory-logs.bicep' = {
  name: 'inventory-logs-${take(deploymentId, 32)}'
  params: {
    environmentName: environment.name
    workspaceId: workspace.id
    logsDestination: environment.properties.?appLogsConfiguration.?destination ?? ''
  }
}

@onlyIfNotExists()
resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'api-inventory-${suffix}'
  location: location
  tags: union(tags, { 'azd-service-name': 'inventoryapi' })
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Multiple'
      secrets: [
        { name: 'api-key', value: apiKey }
      ]
      registries: [
        { server: registry.properties.loginServer, identity: identity.id }
      ]
      ingress: {
        external: true
        targetPort: 3000
        transport: 'http'
        allowInsecure: false
        traffic: [
          { latestRevision: true, weight: 100 }
        ]
      }
    }
    template: {
      terminationGracePeriodSeconds: 60
      containers: [
        {
          name: 'api'
          image: 'mcr.microsoft.com/azuredocs/aci-helloworld:latest'
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'HOST', value: '0.0.0.0' }
            { name: 'PORT', value: '3000' }
            { name: 'CATALOG_FILE', value: '/app/data/catalog.json' }
            { name: 'API_KEY', secretRef: 'api-key' }
          ]
          probes: [
            {
              type: 'Startup'
              tcpSocket: { port: 3000 }
              initialDelaySeconds: 1
              periodSeconds: 5
              failureThreshold: 30
            }
            {
              type: 'Readiness'
              tcpSocket: { port: 3000 }
              periodSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Liveness'
              tcpSocket: { port: 3000 }
              initialDelaySeconds: 30
              periodSeconds: 10
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 1 }
    }
  }
}

@onlyIfNotExists()
resource mcp 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'mcp-inventory-${suffix}'
  location: location
  tags: union(tags, { 'azd-service-name': 'inventorymcp' })
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Multiple'
      registries: [
        { server: registry.properties.loginServer, identity: identity.id }
      ]
      ingress: {
        external: true
        targetPort: 8080
        transport: 'http'
        allowInsecure: false
        traffic: [
          { latestRevision: true, weight: 100 }
        ]
      }
    }
    template: {
      containers: [
        {
          name: 'mcp'
          image: 'mcr.microsoft.com/azuredocs/aci-helloworld:latest'
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'PORT', value: '8080' }
            { name: 'OTEL_TRACES_EXPORTER', value: 'none' }
          ]
          probes: [
            {
              type: 'Startup'
              tcpSocket: { port: 8080 }
              initialDelaySeconds: 1
              periodSeconds: 5
              failureThreshold: 30
            }
            {
              type: 'Readiness'
              tcpSocket: { port: 8080 }
              periodSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Liveness'
              tcpSocket: { port: 8080 }
              initialDelaySeconds: 30
              periodSeconds: 10
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: { minReplicas: 0, maxReplicas: 1 }
    }
  }
}

module entra 'inventory-entra.bicep' = {
  name: 'inventory-entra-${take(deploymentId, 32)}'
  params: {
    suffix: suffix
    serviceManagementReference: serviceManagementReference
  }
}

// Container Apps validates the Entra token before a request reaches the server.
// Later setup runs must not replace client IDs added for deployed agents.
@onlyIfNotExists()
resource mcpAuth 'Microsoft.App/containerApps/authConfigs@2024-03-01' = {
  parent: mcp
  name: 'current'
  properties: {
    platform: { enabled: true }
    globalValidation: {
      unauthenticatedClientAction: 'Return401'
      excludedPaths: [
        '/health'
        '/images/*'
      ]
    }
    identityProviders: {
      azureActiveDirectory: {
        enabled: true
        registration: {
          clientId: entra.outputs.clientId
          openIdIssuer: '${az.environment().authentication.loginEndpoint}${tenant().tenantId}/v2.0'
        }
        validation: {
          allowedAudiences: [
            entra.outputs.clientId
            entra.outputs.identifierUri
          ]
          defaultAuthorizationPolicy: {
            allowedApplications: [
              entra.outputs.azureCliClientId
            ]
          }
        }
      }
    }
  }
}

output registryEndpoint string = registry.properties.loginServer
output registryId string = registry.id
output identityPrincipalId string = identity.properties.principalId
output apiName string = api.name
output apiUrl string = 'https://${api.properties.configuration.ingress.fqdn}'
output mcpName string = mcp.name
output mcpUrl string = 'https://${mcp.properties.configuration.ingress.fqdn}'
output mcpAudience string = entra.outputs.identifierUri
output mcpServicePrincipalId string = entra.outputs.servicePrincipalId
output mcpReadRoleId string = entra.outputs.readRoleId
