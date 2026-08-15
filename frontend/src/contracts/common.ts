/** JSON-safe primitives and helpers used by the frontend/backend contract layer. */
export type JsonPrimitive = string | number | boolean | null;
export type JsonValue = JsonPrimitive | JsonObject | JsonValue[];
export type JsonObject = { [key: string]: JsonValue | undefined };

export type EntityId = string;
export type IsoDateString = string;
export type WeekNumber = number;
export type MoneyAmount = number;

export interface ApiMutationResult extends JsonObject {
  ok?: boolean;
  status?: string;
  message?: string;
  detail?: string;
}

export interface ApiErrorBody extends JsonObject {
  detail?: string;
  message?: string;
  code?: string;
}

export function isJsonObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message.trim()) return error.message;
  if (isJsonObject(error) && typeof error.message === "string" && error.message.trim()) {
    return error.message;
  }
  return fallback;
}
