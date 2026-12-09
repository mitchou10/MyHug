import type { components } from '@/lib/schema'

/** The shapes the backend sends (snake_case): generated from its OpenAPI schema (`pnpm generate:api`). Only the mappers read them. */
type S = components['schemas']

export type WireTask = S['TaskOut']
export type WireLabel = S['LabelOut']
export type WireAnswer = S['AnswerOut']
export type WireRows = S['app__schemas__annotation__RowsOut']
export type WireProgress = S['ProgressOut']
export type WireSchema = S['SchemaOut']
export type WireSchemaColumn = S['SchemaColumnOut']
export type WireColumnDescription = S['ColumnDescriptionOut']
export type WireColumnSummary = S['ColumnSummaryOut']
export type WireProposal = S['ProposalOut']
export type WireRun = S['RunOut']
export type WirePreannotator = S['PreannotatorOut']
export type WireFailedItem = S['FailedItemOut']
export type WireBatch = S['BatchOut']
export type WireStats = S['StatsOut']
export type WireTrainer = S['TrainerOut']
export type WireTraining = S['TrainingOut']
export type WirePlan = S['PlanOut']
