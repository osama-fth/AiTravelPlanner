import { baseUrl } from "$lib/constants";

export interface SessionType {
    session_id: string;
    titolo: string;
    data: string;
}

export interface MessageType {
    role: "user" | "assistant";
    content: string;
}

interface ConversationsStore {
    sessions: SessionType[];
    currentSessionId: string;
    messages: MessageType[];
    loading: boolean;
    nuovaChat: boolean;
    fetchSessions(userId: number): Promise<boolean>;
    fetchHistory(userId: number, sessionId: string): Promise<boolean>;
    setTitolo(sessionId: string, titolo: string): Promise<boolean>;
    sendMessage(userId: number, sessionId: string, message: string): Promise<string | null>;
    newChat(userId: number): void;
    selectSession(userId: number, sessionId: string): Promise<boolean>;
    deleteChat(sessionId: string): Promise<boolean>;
}

function generateSessionId(userId: number): string {
    return `user_${userId}_${crypto.randomUUID()}`;
}

export const storeConversation: ConversationsStore = $state({
    sessions: [],
    currentSessionId: "",
    messages: [],
    loading: false,
    nuovaChat: true,

    async fetchSessions(userId: number): Promise<boolean> {
        try {
            const response = await fetch(
                baseUrl + `/AiTravelPlanner/conversation/sessions/${userId}`
            );
            if (response.ok) {
                storeConversation.sessions = await response.json();
                return true;
            }
            return false;
        } catch (error) {
            console.error("fetchSessions error:", error);
            return false;
        }
    },

    async fetchHistory(userId: number, sessionId: string): Promise<boolean> {
        try {
            const response = await fetch(
                baseUrl + `/AiTravelPlanner/conversation/sessions/${userId}/history/${sessionId}`
            );
            if (response.ok) {
                storeConversation.messages = await response.json();
                return true;
            }
            return false;
        } catch (error) {
            console.error("fetchHistory error:", error);
            return false;
        }
    },

    async setTitolo(sessionId: string, titolo: string): Promise<boolean> {
        try {
            const response = await fetch(
                baseUrl + "/AiTravelPlanner/conversation/sessions/titolo",
                {
                    method: "PATCH",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ session_id: sessionId, titolo })
                }
            );
            return response.ok;
        } catch (error) {
            console.error("setTitolo error:", error);
            return false;
        }
    },

    async sendMessage(userId: number, sessionId: string, message: string): Promise<string | null> {
        try {
            storeConversation.loading = true;
            const response = await fetch(baseUrl + "/AiTravelPlanner/agent/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ user_id: userId, session_id: sessionId, message })
            });
            if (response.ok) {
                const data = await response.json();
                return data.response as string;
            }
            return null;
        } catch (error) {
            console.error("sendMessage error:", error);
            return null;
        } finally {
            storeConversation.loading = false;
        }
    },

    newChat(userId: number): void {
        storeConversation.currentSessionId = generateSessionId(userId);
        storeConversation.messages = [];
        storeConversation.nuovaChat = true;
    },

    async selectSession(userId: number, sessionId: string): Promise<boolean> {
        storeConversation.currentSessionId = sessionId;
        storeConversation.nuovaChat = false;
        return await storeConversation.fetchHistory(userId, sessionId);
    },

    async deleteChat(sessionId: string): Promise<boolean> {
        try {
            const response = await fetch(
                baseUrl + `/AiTravelPlanner/conversation/deletesessions/${sessionId}`,
                {
                    method: "DELETE"
                }
            );
            return response.ok;
        } catch (error) {
            console.error("deleteChat error:", error);
            return false;
        }
    }
});