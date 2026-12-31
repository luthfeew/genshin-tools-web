import type {
	AutomationOverview,
	BannerDetail,
	CharactersSection,
	CheckinSetting,
	ClaimResult,
	Connection,
	DailyClaimLog,
	DiaryView,
	EndgameView,
	GachaItem,
	GameInfo,
	NotesView,
	PublicSearchResult,
	PublicSearchStatus,
	RecordCard,
	SectionResponse,
	ServiceSearchStatus,
	ShareLink,
	ShareView,
	SummaryView,
	User,
	WishImport,
	WishListResponse,
	WishStats
} from './types';

const API_BASE = '/api';

export class ApiError extends Error {
	status: number;
	code: string;

	constructor(status: number, code: string, message: string) {
		super(message);
		this.name = 'ApiError';
		this.status = status;
		this.code = code;
	}
}

type ApiOptions = Omit<RequestInit, 'body'> & { json?: unknown; body?: BodyInit | null };

export async function api<T>(path: string, options: ApiOptions = {}): Promise<T> {
	const { json, headers, ...rest } = options;
	const init: RequestInit = {
		credentials: 'include',
		...rest,
		headers: {
			Accept: 'application/json',
			...(json !== undefined ? { 'Content-Type': 'application/json' } : {}),
			...(headers ?? {})
		}
	};
	if (json !== undefined) {
		init.body = JSON.stringify(json);
	}

	let response: Response;
	try {
		response = await fetch(`${API_BASE}${path}`, init);
	} catch {
		throw new ApiError(0, 'network_error', 'Tidak dapat terhubung ke server.');
	}

	if (response.status === 204) {
		return undefined as T;
	}

	const contentType = response.headers.get('content-type') ?? '';
	const payload = contentType.includes('application/json') ? await response.json() : null;

	if (!response.ok) {
		const detail = payload?.detail;
		let code = 'error';
		let message = `Terjadi kesalahan (${response.status}).`;
		if (typeof detail === 'string') {
			message = detail;
		} else if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
			code = detail.code ?? 'error';
			message = detail.message ?? message;
		} else if (Array.isArray(detail) && detail[0]?.msg) {
			code = 'validation_error';
			message = String(detail[0].msg);
		}
		throw new ApiError(response.status, code, message);
	}

	return payload as T;
}

export function errorMessage(error: unknown): string {
	if (error instanceof ApiError) return error.message;
	if (error instanceof Error) return error.message;
	return 'Terjadi kesalahan tak terduga.';
}

function qs(params: Record<string, string | number | boolean | undefined | null | number[]>): string {
	const search = new URLSearchParams();
	for (const [key, value] of Object.entries(params)) {
		if (value === undefined || value === null || value === '') continue;
		if (Array.isArray(value)) {
			for (const item of value) search.append(key, String(item));
		} else {
			search.set(key, String(value));
		}
	}
	const str = search.toString();
	return str ? `?${str}` : '';
}

// ------------------------------------------------------------------ auth

export const authApi = {
	me: () => api<User>('/auth/me'),
	register: (body: { email: string; password: string; display_name?: string }) =>
		api<User>('/auth/register', { method: 'POST', json: body }),
	login: (body: { email: string; password: string }) =>
		api<User>('/auth/login', { method: 'POST', json: body }),
	logout: () => api<void>('/auth/logout', { method: 'POST' })
};

// ------------------------------------------------------------------ connections

export type ConnectionCreate = {
	cookie?: string;
	authkey?: string;
	uid?: string;
	game?: string;
	storage_mode?: 'session' | 'persistent';
	label?: string;
};

export const connectionsApi = {
	list: () => api<Connection[]>('/connections'),
	get: (id: number) => api<Connection>(`/connections/${id}`),
	create: (body: ConnectionCreate) =>
		api<Connection>('/connections', { method: 'POST', json: body }),
	update: (id: number, body: { label?: string; storage_mode?: 'session' | 'persistent' }) =>
		api<Connection>(`/connections/${id}`, { method: 'PATCH', json: body }),
	remove: (id: number) => api<void>(`/connections/${id}`, { method: 'DELETE' }),
	refresh: (id: number) => api<Connection>(`/connections/${id}/refresh`, { method: 'POST' }),
	setAuthkey: (id: number, body: { authkey: string; game: string; uid?: string }) =>
		api<Connection>(`/connections/${id}/authkey`, { method: 'POST', json: body }),
	removeAuthkey: (id: number, game: string) =>
		api<Connection>(`/connections/${id}/authkey/${game}`, { method: 'DELETE' }),
	selectAccount: (id: number, accountId: number) =>
		api<Connection>(`/connections/${id}/accounts/${accountId}`, {
			method: 'PATCH',
			json: { selected: true }
		})
};

// ------------------------------------------------------------------ chronicle

export const chronicleApi = {
	summary: (id: number, game: string, lang?: string) =>
		api<SectionResponse<SummaryView>>(
			`/connections/${id}/chronicle/${game}/summary${qs({ lang })}`
		),
	characters: (id: number, game: string, lang?: string) =>
		api<SectionResponse<CharactersSection>>(
			`/connections/${id}/chronicle/${game}/characters${qs({ lang })}`
		),
	notes: (id: number, game: string, lang?: string) =>
		api<SectionResponse<NotesView>>(`/connections/${id}/chronicle/${game}/notes${qs({ lang })}`),
	endgame: (id: number, game: string, previous = false, lang?: string) =>
		api<SectionResponse<EndgameView>>(
			`/connections/${id}/chronicle/${game}/endgame${qs({ previous, lang })}`
		),
	diary: (id: number, game: string, month?: string | number, lang?: string) =>
		api<SectionResponse<DiaryView>>(
			`/connections/${id}/chronicle/${game}/diary${qs({ month, lang })}`
		)
};

// ------------------------------------------------------------------ wishes

export const wishesApi = {
	startImport: (connId: number, game: string) =>
		api<WishImport>(`/connections/${connId}/wishes/import`, {
			method: 'POST',
			json: { game }
		}),
	getImport: (connId: number, importId: number) =>
		api<WishImport>(`/connections/${connId}/wishes/imports/${importId}`),
	listImports: (connId: number, game?: string) =>
		api<WishImport[]>(`/connections/${connId}/wishes/imports${qs({ game })}`),
	runImport: (connId: number, importId: number) =>
		api<WishImport>(`/connections/${connId}/wishes/imports/${importId}/run`, { method: 'POST' }),
	stats: (connId: number, game: string) =>
		api<WishStats>(`/connections/${connId}/wishes/stats${qs({ game })}`),
	list: (
		connId: number,
		params: {
			game: string;
			limit?: number;
			offset?: number;
			banner_type?: number[];
			rarity?: number;
		}
	) => api<WishListResponse>(`/connections/${connId}/wishes${qs(params)}`),
	clear: (connId: number, game: string) =>
		api<{ deleted: number }>(`/connections/${connId}/wishes${qs({ game })}`, {
			method: 'DELETE'
		}),
	listShares: (connId: number, game?: string) =>
		api<ShareLink[]>(`/connections/${connId}/wishes/shares${qs({ game })}`),
	createShare: (connId: number, body: { game: string; include_uid: boolean }) =>
		api<ShareLink>(`/connections/${connId}/wishes/shares`, { method: 'POST', json: body }),
	deleteShare: (connId: number, shareId: number) =>
		api<void>(`/connections/${connId}/wishes/shares/${shareId}`, { method: 'DELETE' })
};

// ------------------------------------------------------------------ public player search

export const publicSearchApi = {
	status: () => api<PublicSearchStatus>('/public/search/status'),
	lookup: <T>(game: string, uid: string, section: string, lang?: string, previous = false) =>
		api<PublicSearchResult<T>>(
			`/public/uid/${encodeURIComponent(game)}/${encodeURIComponent(uid)}/${encodeURIComponent(section)}${qs({ lang, previous })}`
		)
};

export const adminApi = {
	getPublicSearch: () => api<ServiceSearchStatus>('/admin/public-search'),
	savePublicSearch: (cookie: string, enabled = true) =>
		api<ServiceSearchStatus>('/admin/public-search', {
			method: 'PUT',
			json: { cookie, enabled }
		}),
	useConnectionForPublicSearch: (connectionId: number) =>
		api<ServiceSearchStatus>(`/admin/public-search/from-connection/${connectionId}`, {
			method: 'POST'
		}),
	togglePublicSearch: (enabled: boolean) =>
		api<ServiceSearchStatus>('/admin/public-search', {
			method: 'PATCH',
			json: { enabled }
		}),
	deletePublicSearch: () => api<void>('/admin/public-search', { method: 'DELETE' })
};

export const publicApi = {
	share: (token: string) => api<ShareView>(`/public/share/${token}`)
};

// ------------------------------------------------------------------ automation

export const automationApi = {
	get: (connId: number) => api<AutomationOverview>(`/connections/${connId}/automation`),
	toggle: (connId: number, game: string, enabled: boolean) =>
		api<CheckinSetting>(`/connections/${connId}/automation/${game}`, {
			method: 'PUT',
			json: { enabled }
		}),
	run: (connId: number, game: string) =>
		api<ClaimResult>(`/connections/${connId}/automation/${game}/run`, { method: 'POST' }),
	logs: (connId: number, game?: string, limit = 50) =>
		api<DailyClaimLog[]>(`/connections/${connId}/automation/logs${qs({ game, limit })}`)
};

// ------------------------------------------------------------------ tools

export const toolsApi = {
	games: () => api<GameInfo[]>('/tools/games'),
	banners: (game: string, lang = 'en-us', connectionId?: number) =>
		api<BannerDetail[]>(`/tools/banners${qs({ game, lang, connection_id: connectionId })}`),
	gachaItems: (game: string, lang = 'en-us', connectionId?: number) =>
		api<GachaItem[]>(`/tools/gacha-items${qs({ game, lang, connection_id: connectionId })}`),
	recordCard: (hoyolabId: number, lang = 'en-us') =>
		api<RecordCard>(`/tools/record-card/${hoyolabId}${qs({ lang })}`),
	redeem: (connId: number, code: string, game: string) =>
		api<{ ok: boolean; message: string }>(`/connections/${connId}/redeem`, {
			method: 'POST',
			json: { code, game }
		})
};
