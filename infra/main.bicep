// Two Foundry accounts with one deployment per run and an API Management gateway in front.
param location string = resourceGroup().location

var suffix = uniqueString(resourceGroup().id)
var modelName = 'gpt-6-luna'
var modelVersion = '2026-09-22'
// Cognitive Services OpenAI User
var openAiUserRoleId = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'

// Capacity is in thousands of tokens per minute. One deployment per run, 'x' and 'y' are the accounts.
var deploymentsX = [
  { name: 'load-s1', sku: 'GlobalStandard', capacity: 150 }
  { name: 'load-s2', sku: 'GlobalStandard', capacity: 150 }
  { name: 'load-s3', sku: 'GlobalStandard', capacity: 75 }
  { name: 'load-s4', sku: 'GlobalStandard', capacity: 150 }
  { name: 'load-s5a', sku: 'GlobalStandard', capacity: 150 }
  { name: 'load-s5b', sku: 'GlobalStandard', capacity: 150 }
]
var deploymentsY = [
  { name: 'load-s3', sku: 'GlobalStandard', capacity: 75 }
  { name: 'load-s4', sku: 'DataZoneStandard', capacity: 150 }
  { name: 'load-s5a', sku: 'DataZoneStandard', capacity: 150 }
  { name: 'load-s5b', sku: 'DataZoneStandard', capacity: 150 }
]
var poolNames = ['pool-s3', 'pool-s4', 'pool-s5a']
var apiNames = ['one', 's3', 's4', 's5a', 'size']
var policies = [
  loadTextContent('policies/one.xml')
  loadTextContent('policies/s3.xml')
  loadTextContent('policies/s4.xml')
  loadTextContent('policies/s5a.xml')
  loadTextContent('policies/size.xml')
]

resource accounts 'Microsoft.CognitiveServices/accounts@2025-06-01' = [
  for label in ['x', 'y']: {
    name: 'contoso-sc-mf-gwscale-${label}-${suffix}'
    location: location
    kind: 'AIServices'
    sku: { name: 'S0' }
    properties: {
      customSubDomainName: 'contoso-sc-mf-gwscale-${label}-${suffix}'
      disableLocalAuth: true
      publicNetworkAccess: 'Enabled'
    }
  }
]

// Deployments of one account cannot be created at the same time.
@batchSize(1)
resource modelsX 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = [
  for item in deploymentsX: {
    parent: accounts[0]
    name: item.name
    sku: { name: item.sku, capacity: item.capacity }
    properties: {
      model: { format: 'OpenAI', name: modelName, version: modelVersion }
      versionUpgradeOption: 'NoAutoUpgrade'
    }
  }
]

@batchSize(1)
resource modelsY 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = [
  for item in deploymentsY: {
    parent: accounts[1]
    name: item.name
    sku: { name: item.sku, capacity: item.capacity }
    properties: {
      model: { format: 'OpenAI', name: modelName, version: modelVersion }
      versionUpgradeOption: 'NoAutoUpgrade'
    }
  }
]

resource apim 'Microsoft.ApiManagement/service@2024-05-01' = {
  name: 'contoso-sc-apim-gwscale-${take(suffix, 6)}'
  location: location
  sku: { name: 'BasicV2', capacity: 1 }
  identity: { type: 'SystemAssigned' }
  properties: {
    publisherEmail: 'apim-admin@example.com'
    publisherName: 'gateway scaling test'
  }
}

resource roles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for index in [0, 1]: {
    scope: accounts[index]
    name: guid(accounts[index].id, apim.id, openAiUserRoleId)
    properties: {
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', openAiUserRoleId)
      principalId: apim.identity.principalId
      principalType: 'ServicePrincipal'
    }
  }
]

resource backends 'Microsoft.ApiManagement/service/backends@2024-05-01' = [
  for (label, index) in ['x', 'y']: {
    parent: apim
    name: 'acc-${label}'
    properties: {
      protocol: 'http'
      url: 'https://contoso-sc-mf-gwscale-${label}-${suffix}.openai.azure.com/openai/v1'
    }
    dependsOn: [accounts[index]]
  }
]

// One pool per pool run, so parallel runs do not share a round robin counter.
resource pools 'Microsoft.ApiManagement/service/backends@2024-05-01' = [
  for name in poolNames: {
    parent: apim
    name: name
    properties: {
      type: 'Pool'
      pool: {
        services: [
          { id: backends[0].id, priority: 1, weight: 1 }
          { id: backends[1].id, priority: 1, weight: 1 }
        ]
      }
    }
  }
]

resource apis 'Microsoft.ApiManagement/service/apis@2024-05-01' = [
  for name in apiNames: {
    parent: apim
    name: name
    properties: {
      displayName: name
      path: name
      protocols: ['https']
      subscriptionRequired: true
    }
  }
]

resource operations 'Microsoft.ApiManagement/service/apis/operations@2024-05-01' = [
  for (name, index) in apiNames: {
    parent: apis[index]
    name: 'chat'
    properties: {
      displayName: 'chat completions'
      method: 'POST'
      urlTemplate: '/chat/completions'
    }
  }
]

resource apiPolicies 'Microsoft.ApiManagement/service/apis/policies@2024-05-01' = [
  for (name, index) in apiNames: {
    parent: apis[index]
    name: 'policy'
    properties: {
      format: 'rawxml'
      value: policies[index]
    }
    dependsOn: [backends, pools, operations]
  }
]

resource loadtest 'Microsoft.ApiManagement/service/subscriptions@2024-05-01' = {
  parent: apim
  name: 'loadtest'
  properties: {
    displayName: 'loadtest'
    scope: '/apis'
    state: 'active'
  }
  dependsOn: [apis]
}

output gatewayUrl string = apim.properties.gatewayUrl
output apimId string = apim.id
output accountX string = accounts[0].name
output accountY string = accounts[1].name
