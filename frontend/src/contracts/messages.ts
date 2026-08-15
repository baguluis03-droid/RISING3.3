import type { JsonObject } from "./common";

export type MessagePriority = "low" | "normal" | "high" | "urgent";
export type MessageDetailMode = "conversation" | "proposal" | "contract" | "alert";

export interface CareerMessage extends JsonObject {
  id: string;
  message_type?: string;
  priority?: MessagePriority;
  sender_type?: string;
  sender_name?: string;
  sender?: string;
  title?: string;
  subtitle?: string;
  body?: string;
  message_text?: string;
  fictional_date?: string;
  created_week?: number;
  read?: boolean;
  unread?: boolean;
  action_required?: boolean;
  action_type?: string;
  action_payload?: JsonObject;
  metadata?: JsonObject;
  thread_id?: string;
  detail_mode?: MessageDetailMode;
  next_route?: string;
}

export interface CareerMessagesResponse extends JsonObject {
  messages?: CareerMessage[];
  unread_total?: number;
  total?: number;
}

export interface CareerThreadResponse extends JsonObject {
  thread_id?: string;
  messages?: CareerMessage[];
  thread_messages?: CareerMessage[];
  negotiation?: JsonObject;
}

export interface MessagesMetaResponse extends JsonObject {
  type_labels?: Record<string, string>;
  categories?: Record<string, string[]>;
  priorities?: MessagePriority[];
}

export interface MessageActionPayload extends JsonObject {
  action: string;
  payload?: JsonObject;
}
