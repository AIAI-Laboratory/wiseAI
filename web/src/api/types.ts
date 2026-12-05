export type PlatformName = 'facebook' | 'instagram' | 'tiktok' | 'linkedin'
export type ExecutionMode = 'automatic' | 'manual'
export type ImageMode = 'reference' | 'edit'

export interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
}

export interface Message {
  id: number
  role: 'user' | 'assistant'
  content: string
  status: 'pending' | 'complete' | 'failed' | 'interrupted'
  created_at: string
}

export interface ConversationRunSummary {
  run_id: string
  run_kind: string
  status: string
  created_at: string
}

export interface ImageRequestSummary {
  id: string
  prompt: string
  mode: ImageMode
  source_artifact_id: string | null
  source_media_type: string | null
  result_artifact_id: string | null
  result_media_type: string | null
  status: string
  error: string | null
  created_at: string
}

export interface ConversationEvent<
  T = Message | ConversationRunSummary | ImageRequestSummary,
> {
  id: number
  kind: 'chat' | 'run' | 'image'
  created_at: string
  data: T
}

export interface ConversationPage {
  items: Conversation[]
  next_offset: number | null
}

export interface MessagePage {
  items: Message[]
}

export interface EventPage {
  items: ConversationEvent[]
  next_after_id: number | null
}

export interface RunPage {
  items: ConversationRunSummary[]
  next_offset: number | null
}

export interface PostTarget {
  platform: PlatformName
  format: 'feed' | 'carousel'
  target_chars: number
}

export interface ImageVariantSpec {
  variant_id: string
  width: number
  height: number
  layout: string
  platform: PlatformName | null
}

export interface ContentRunOptions {
  platforms: PostTarget[]
  image_variants: ImageVariantSpec[]
}

export interface CreateRunRequest {
  brief: string
  config_overrides?: Record<string, Record<string, unknown>>
  content_options?: ContentRunOptions
  platforms?: PlatformName[]
  overrides?: Record<string, unknown>
  execution_mode?: ExecutionMode
}

export interface ConversationRunRequest extends CreateRunRequest {
  client_request_id: string
}

export interface RunAcceptedResponse {
  run_id: string
  status: 'queued' | 'ready'
}

export interface SafeError {
  code: string
  message: string
}

export interface ArtifactReference {
  artifact_id: string
  media_type: string
}

export interface StepState {
  status: 'running' | 'succeeded' | 'failed' | 'skipped' | 'interrupted'
  input: unknown | null
  output: unknown | null
  error: SafeError | null
  started_at: string | null
  finished_at: string | null
}

export interface StepAttempt {
  step_id: string
  attempt: number
  state: StepState
  artifacts: ArtifactReference[]
}

export interface RunDetail {
  run_id: string
  run_kind: string
  status: string
  steps: StepAttempt[]
  brief: string | null
  execution_mode: ExecutionMode
  content_options: ContentRunOptions | null
}

export interface PlatformProfile {
  copy: {
    max_chars: number
    tone: string
    hashtags: { min: number; max: number }
    cta: boolean
    template: string
  }
  image: {
    aspect: string
    size: string
    style_hint: string
  }
  prompt_template: string
}

export interface PlatformsResponse {
  defaults: {
    language: string
    images_per_platform: number
    models: Record<string, string>
    retry: { max_attempts: number; backoff_s: number }
    timeouts: { text_s: number; image_s: number }
  }
  platforms: Record<PlatformName, PlatformProfile>
}

export interface PipelineStep {
  id: string
  label: string
  position: number
  type: string
  version: number
  input_schema: Record<string, unknown>
  output_schema: Record<string, unknown>
  config_schema: Record<string, unknown>
  fields: Array<Record<string, unknown>>
}

export interface PipelineResponse {
  version: string
  steps: PipelineStep[]
}

export interface ImageEditResponse {
  artifact_id: string
  media_type: string
}

export type ArtifactKind = 'run' | 'image-edit'
export interface HealthResponse {
  status: 'ok'
}

export interface LlmHealthResponse {
  status: 'ok' | 'error'
  service?: string
}

export type LlmModel = 'content-text' | 'content-image'

export interface LlmProbeModelResult {
  status: 'ok' | 'error'
  error?: string | null
}

export interface LlmProbeResponse {
  proxy: 'ok' | 'error'
  models: Partial<Record<LlmModel, LlmProbeModelResult>>
}

export interface PipelineConfigResponse {
  steps: Record<string, Record<string, unknown>>
}

interface StepTestRequestOptions {
  step_id: string
  config_override?: Record<string, unknown>
  platform?: PlatformName
}

export type CreateStepTestRequest = StepTestRequestOptions &
  (
    | {
        input_override: Record<string, unknown>
        source_run_id?: never
      }
    | {
        source_run_id: string
        input_override?: never
      }
  )

export interface ImageEditSummary {
  artifact_id: string
  media_type: string
  source_artifact_id: string
  source_media_type: string
  prompt: string
  mode: ImageMode
  created_at: string
}

export interface ImageEditPage {
  items: ImageEditSummary[]
  next_offset: number | null
}
