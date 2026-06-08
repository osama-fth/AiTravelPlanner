import { baseUrl } from '$lib/constants';

export interface SessionType {
	session_id: string;
	titolo: string;
	data: string;
}

export interface MessageType {
	role: 'user' | 'assistant';
	content: string;
	reasoning?: string | null;
	status?: string | null;
}

export interface SendMessageResult {
	response: string;
	reasoning?: string | null;
	status: string;
}

interface ConversationsStore {
	sessions: SessionType[];
	currentSessionId: string;
	messages: MessageType[];
	loading: boolean;
	nuovaChat: boolean;
	abortController: AbortController | null;
	fetchSessions(userId: number): Promise<boolean>;
	fetchHistory(userId: number, sessionId: string): Promise<boolean>;
	fetchSessionName(sessionId: string): Promise<string | null>;
	sendMessage(
		userId: number,
		sessionId: string,
		message: string,
		msgIndex: number
	): Promise<SendMessageResult | null>;
	cancelRun(userId: number, sessionId: string): Promise<boolean>;
	newChat(userId: number): void;
	selectSession(userId: number, sessionId: string): Promise<boolean>;
	deleteChat(sessionId: string): Promise<boolean>;
}

function generateSessionId(userId: number): string {
	return `user_${userId}_${crypto.randomUUID()}`;
}

export const storeConversation: ConversationsStore = $state({
	sessions: [],
	currentSessionId: '',
	messages: [],
	loading: false,
	nuovaChat: true,
	abortController: null,

	async fetchSessions(userId: number): Promise<boolean> {
		try {
			const response = await fetch(baseUrl + `/AiTravelPlanner/conversation/sessions/${userId}`);
			if (response.ok) {
				storeConversation.sessions = await response.json();
				return true;
			}
			return false;
		} catch (error) {
			console.error('fetchSessions error:', error);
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
			console.error('fetchHistory error:', error);
			return false;
		}
	},

	async fetchSessionName(sessionId: string): Promise<string | null> {
		try {
			const response = await fetch(
				baseUrl + `/AiTravelPlanner/conversation/session-name/${sessionId}`
			);
			if (response.ok) {
				const data = await response.json();
				return data.name ?? null;
			}
			return null;
		} catch {
			return null;
		}
	},

	async sendMessage(
		userId: number,
		sessionId: string,
		message: string,
		msgIndex: number
	): Promise<SendMessageResult | null> {
		try {
			storeConversation.loading = true;
			storeConversation.abortController = new AbortController();
			const response = await fetch(baseUrl + '/AiTravelPlanner/agent/chat', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ user_id: userId, session_id: sessionId, message }),
				signal: storeConversation.abortController.signal
			});

			if (response.ok && response.body) {
				const reader = response.body.getReader();
				const decoder = new TextDecoder();
				let fullResponse = '';
				let fullReasoning = '';
				let finalStatus = 'ok';

				let buffer = '';

				while (true) {
					const { value, done } = await reader.read();
					if (done) break;

					buffer += decoder.decode(value, { stream: true });
					const lines = buffer.split('\n');
					buffer = lines.pop() || '';

					lines.forEach(line => {
						if (line.startsWith('data: ')) {
							const dataStr = line.slice(6);
							if (dataStr) {
								try {
									const data = JSON.parse(dataStr);
									if (data.type === 'content') {
										fullResponse += data.value;
										storeConversation.messages[msgIndex].content = fullResponse;
									} else if (data.type === 'reasoning') {
										fullReasoning = data.value;
										storeConversation.messages[msgIndex].reasoning = fullReasoning;
									} else if (data.type === 'status') {
										finalStatus = data.value;
										storeConversation.messages[msgIndex].status = finalStatus;
									}
								} catch (e) {
									console.error('Error parsing SSE data:', e);
								}
							}
						}
					});
				}

				return {
					response: fullResponse,
					reasoning: fullReasoning || null,
					status: finalStatus
				};
			}
			const errorText = await response.text().catch(() => 'Errore durante la richiesta.');
			return {
				response: errorText || 'Errore durante la richiesta.',
				reasoning: null,
				status: 'error'
			};
		} catch (error) {
			if ((error as Error).name === 'AbortError') {
				return null;
			}
			console.error('sendMessage error:', error);
			return {
				response: 'Errore di rete o timeout durante l\'invio del messaggio.',
				reasoning: null,
				status: 'error'
			};
		} finally {
			storeConversation.loading = false;
			storeConversation.abortController = null;
		}
	},

	async cancelRun(userId: number, sessionId: string): Promise<boolean> {
		try {
			if (storeConversation.abortController) {
				storeConversation.abortController.abort();
			}
			const response = await fetch(baseUrl + '/AiTravelPlanner/agent/cancel', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ user_id: userId, session_id: sessionId })
			});
			return response.ok;
		} catch (error) {
			console.error('cancelRun error:', error);
			return false;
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
					method: 'DELETE'
				}
			);
			return response.ok;
		} catch (error) {
			console.error('deleteChat error:', error);
			return false;
		}
	}
});

/**
 * Status delle risposte assistant che indicano che la run è stata effettivamente
 * persistita lato backend (e quindi sopravvive al reload).
 * - 'ok'      -> persistita da Agno
 * - 'blocked' -> persistita manualmente dal backend (guardrail)
 * Tutti gli altri status (error, timeout, cancelled, empty) sono effimeri.
 */
export const PERSISTED_STATUSES = new Set(['ok', 'blocked']);
