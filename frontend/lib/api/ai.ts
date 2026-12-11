/**
 * AI API
 * Handles AI model management, chat, and analysis
 */

import { apiClient as client, ApiError } from "./client";

interface ChatResponse {
  message: string;
  model: string;
  latency_ms: number;
}

interface AnalyzeAlertResponse {
  analysis: string;
  severity: "low" | "medium" | "high" | "critical";
  iocs: string[];
  recommendations: string[];
}

interface TimelineEvent {
  timestamp: string;
  event_type: string;
  description: string;
  source: string;
}

interface BuildTimelineResponse {
  timeline: TimelineEvent[];
  summary: string;
}

interface GenerateReportRequest {
  title: string;
  events: TimelineEvent[];
  format?: "markdown" | "html" | "pdf";
}

interface GenerateReportResponse {
  report: string;
  format: string;
  generated_at: string;
}

/**
 * List available AI models
 */
export async function listAIModels(): Promise<AIModel[]> {
  return client.get<AIModel[]>("/api/v1/ai/models");
}

/**
 * Get AI model by ID (resolved from the model list endpoint)
 */
export async function getAIModel(id: string): Promise<AIModel> {
  const res = await listAIModelsAdmin();
  const model = res.models?.find((m) => m.id === id);
  if (!model) {
    throw new ApiError(404, `AI model '${id}' not found`);
  }
  return model;
}

/**
 * Test AI model connection
 */
export async function testAIModel(id: string): Promise<TestModelResponse> {
  return client.post<TestModelResponse>("/api/v1/ai/models/test", { model_id: id });
}

/**
 * Set default AI model
 */
export async function setDefaultAIModel(id: string): Promise<SetDefaultModelResponse> {
  return client.post<SetDefaultModelResponse>("/api/v1/ai/models/default", { model_id: id });
}

/**
 * Send chat message
 */
export async function sendChatMessage(
  message: string,
  conversationId?: string,
  modelId?: string
): Promise<ChatResponse> {
  return client.post<ChatResponse>("/api/v1/ai/chat", {
    message,
    conversation_id: conversationId,
    model_id: modelId,
  });
}

/**
 * Analyze security alert
 */
export async function analyzeAlert(alertData: {
  alert_id?: string;
  title: string;
  description: string;
  source: string;
  timestamp: string;
  raw_data?: Record<string, unknown>;
}): Promise<AnalyzeAlertResponse> {
  return client.post<AnalyzeAlertResponse>("/api/v1/ai/analyze-alert", alertData, 120000);
}

/**
 * Build investigation timeline
 */
export async function buildTimeline(events: TimelineEvent[]): Promise<BuildTimelineResponse> {
  return client.post<BuildTimelineResponse>("/api/v1/build-timeline", { events }, 120000);
}

/**
 * Generate investigation report
 */
export async function generateReport(
  request: GenerateReportRequest
): Promise<GenerateReportResponse> {
  return client.post<GenerateReportResponse>("/api/v1/ai/generate-report", request, 120000);
}

// AI Model Management (admin)
export interface AIModel {
  id: string;
  provider: string;
  display_name: string;
  description?: string;
  enabled: boolean;
  is_default: boolean;
  capabilities?: {
    chat?: boolean;
    json?: boolean;
    vision?: boolean;
    tools?: boolean;
  };
  max_tokens?: number;
  config?: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AIModelListResponse {
  models: AIModel[];
  total: number;
  default_model_id?: string;
}

export interface SetDefaultModelRequest {
  model_id: string;
}

export interface SetDefaultModelResponse {
  success: boolean;
  model_id: string;
  message: string;
}

export interface TestModelRequest {
  model_id: string;
}

export interface TestModelResponse {
  success: boolean;
  model_id: string;
  latency_ms?: number;
  provider_raw?: string;
  error_message?: string;
  response?: string;
}

export async function listAIModelsAdmin(skip = 0, limit = 100): Promise<AIModelListResponse> {
  return client.get(`/api/v1/ai/models?skip=${skip}&limit=${limit}`);
}

export async function getDefaultModel(): Promise<AIModel> {
  return client.get("/api/v1/ai/models/default");
}

export async function setDefaultModel(
  data: SetDefaultModelRequest
): Promise<SetDefaultModelResponse> {
  return client.post("/api/v1/ai/models/default", data);
}

export async function testModelAdmin(data: TestModelRequest): Promise<TestModelResponse> {
  return client.post("/api/v1/ai/models/test", data);
}

// Export AI API object
export const aiApi = {
  listModels: listAIModels,
  getModel: getAIModel,
  testModel: testAIModel,
  setDefaultModel: setDefaultAIModel,
  chat: sendChatMessage,
  analyzeAlert: analyzeAlert,
  buildTimeline: buildTimeline,
  generateReport: generateReport,
  // Admin
  listModelsAdmin: listAIModelsAdmin,
  getDefaultModel: getDefaultModel,
  setDefaultModelAdmin: setDefaultModel,
  testModelAdmin: testModelAdmin,
};
