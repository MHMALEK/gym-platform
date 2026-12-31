import { apiGetPath, apiPost } from "./api";

export type ChatMessage = {
  id: number;
  sender_type: "coach" | "client";
  body: string;
  created_at: string;
};

export async function listMessages(clientId: number): Promise<ChatMessage[]> {
  return (await apiGetPath<{ items: ChatMessage[] }>(`clients/${clientId}/messages`)).items;
}

export async function sendMessage(clientId: number, body: string): Promise<ChatMessage> {
  return (await apiPost<{ message: ChatMessage }>(`clients/${clientId}/messages`, { body })).message;
}
