import type { components } from '@/shared/api/schema'

type Schemas = components['schemas']

export type HealthResponse = Schemas['HealthResponse']

export type RowError = Schemas['RowError']
export type JobCreated = Schemas['JobCreated']
export type JobStatus = Schemas['JobStatus']
export type JobStatusResponse = Schemas['JobStatusResponse']

export type RowStatus = Schemas['RowStatus']
export type Sentiment = Schemas['Sentiment']
export type ReviewAnalysis = Schemas['ReviewAnalysis']
export type AttributeSentiment = Schemas['AttributeSentiment']
export type Agent3Output = Schemas['Agent3Output']
export type AttributeImportance = Schemas['AttributeImportance']
export type ReviewContext = Schemas['ReviewContext']
export type JobResultsResponse = Schemas['JobResultsResponse']

export type AttributeCreate = Schemas['AttributeCreate']
export type AttributeDefinition = Schemas['AttributeDefinition']
export type BrandAttributeItem = Schemas['BrandAttributeItem']
