import type { components } from '@/shared/api/schema'

type Schemas = components['schemas']

export type HealthResponse = Schemas['HealthResponse']

export type PasscodeVerifyRequest = Schemas['PasscodeVerifyRequest']
export type TokenResponse = Schemas['TokenResponse']
export type AuthSessionResponse = Schemas['AuthSessionResponse']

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

export type ApprovalStatus = Schemas['ApprovalStatus']
export type BrandVoice = Schemas['BrandVoice']
export type GuardrailStatus = Schemas['GuardrailStatus']
export type PublishingStatus = Schemas['PublishingStatus']
export type GuardrailFinding = Schemas['GuardrailFinding']
export type ResponseJobCreated = Schemas['ResponseJobCreated']
export type ResponseItem = Schemas['ResponseItem']
export type ResponseJobResults = Schemas['ResponseJobResults']
export type ResponseUploadCreated = Schemas['ResponseUploadCreated']
export type ResponseUploadStartRequest = Schemas['ResponseUploadStartRequest']
export type ResponseUploadStartResponse = Schemas['ResponseUploadStartResponse']
export type ResponseUploadStatusResponse = Schemas['ResponseUploadStatusResponse']
