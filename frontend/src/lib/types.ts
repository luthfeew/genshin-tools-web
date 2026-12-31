export type User = {
	id: number;
	email: string;
	display_name: string;
	is_admin: boolean;
};

export type PublicSearchStatus = {
	enabled: boolean;
	status: string;
	games: GameInfo[];
	sections: string[];
};

export type PublicSearchResult<T> = {
	section: string;
	game: string;
	uid: string;
	data: T;
};

export type ServiceSearchStatus = {
	configured: boolean;
	enabled: boolean;
	status: string;
	hoyolab_uid: string | null;
	last_error: string | null;
	updated_at: string | null;
	available: boolean;
	allowed_sections: string[];
};

export type CookieStatus = 'ok' | 'invalid' | 'needs_verification' | 'unverified' | 'authkey_only';

export type GameAccount = {
	id: number;
	game: string;
	uid: string;
	nickname: string | null;
	level: number | null;
	server: string | null;
	selected: boolean;
};

export type AuthkeyInfo = {
	game: string;
	uid: string;
	expires_at: string;
	expired: boolean;
};

export type CheckinSetting = {
	game: string;
	enabled: boolean;
	last_run_at: string | null;
	last_status: string | null;
	last_message: string | null;
};

export type Connection = {
	id: number;
	label: string;
	hoyolab_uid: string | null;
	storage_mode: 'session' | 'persistent';
	cookie_status: CookieStatus;
	has_cookies: boolean;
	authkeys: AuthkeyInfo[];
	last_verified_at: string | null;
	last_error: string | null;
	created_at: string;
	accounts: GameAccount[];
	checkins: CheckinSetting[];
};

export type DailyClaimLog = {
	id: number;
	game: string;
	status: string;
	message: string;
	reward_name: string | null;
	reward_amount: number | null;
	claimed_at: string;
};

export type GameInfo = {
	key: string;
	name: string;
	short_name: string;
	accent: string;
	supports_wishes: boolean;
	wish_label: string | null;
	supports_diary: boolean;
	supports_notes: boolean;
	supports_endgame: boolean;
	endgame_label: string | null;
};

export type WishImport = {
	id: number;
	connection_id: number;
	game: string;
	status: 'pending' | 'running' | 'done' | 'failed';
	total_fetched: number;
	error: string | null;
	created_at: string;
	finished_at: string | null;
};

export type FiveStarPull = {
	id: string;
	name: string;
	pulls: number;
	time: string;
	featured: boolean | null;
	banner_name?: string;
};

export type BannerStats = {
	banner_type: number;
	banner_types: number[];
	banner_name: string;
	total: number;
	pity: number;
	pity_soft_threshold: number;
	hard_pity: number;
	five_stars: FiveStarPull[];
	four_star_count: number;
	featured_wins: number;
	featured_losses: number;
	featured_win_rate: number | null;
	average_five_star_pulls: number | null;
};

export type WishRow = {
	wish_id: string;
	banner_type: number;
	name: string;
	item_type: string;
	rarity: number;
	time: string;
};

export type WishStats = {
	game: string;
	uid: string | null;
	include_uid: boolean;
	total: number;
	five_star_count: number;
	four_star_count: number;
	banners: BannerStats[];
	five_stars: FiveStarPull[];
	four_stars?: WishRow[];
	updated_at?: string | null;
};

export type WishListResponse = {
	total: number;
	items: WishRow[];
};

export type ShareLink = {
	id: number;
	token: string;
	kind: string;
	game: string;
	include_uid: boolean;
	url: string;
	created_at: string;
};

export type ShareView = {
	token: string;
	game: string;
	owner_name: string;
	created_at: string;
	stats: WishStats;
	pulls: WishRow[];
};

export type AutomationOverview = {
	connection_id: number;
	games: CheckinSetting[];
	logs: DailyClaimLog[];
	can_automate: boolean;
	storage_mode: 'session' | 'persistent';
};

export type ClaimResult = {
	status: 'claimed' | 'already_claimed' | 'needs_verification';
	message: string;
	reward_name: string | null;
	reward_amount: number | null;
	claimed_at: string;
};

export type BannerUpItem = {
	name: string;
	type: string;
	element: string;
	icon: string;
};

export type BannerDetail = {
	id: string;
	name: string;
	banner_type: string;
	date_range: string;
	featured_five_stars: BannerUpItem[];
	featured_four_stars: BannerUpItem[];
};

export type GachaItem = {
	id: number;
	name: string;
	type: string;
	rarity: number;
};

export type RecordCard = {
	hoyolab_id: number;
	nickname: string | null;
	level: number | null;
	uid: number | null;
	game_name: string | null;
	public: boolean | null;
	url: string | null;
	data: { name: string; value: string }[];
};

// ------------------------------------------------------------------ chronicle DTOs

export type CharacterView = {
	id: number;
	name: string;
	element: string;
	rarity: number;
	icon: string;
	level: number;
	extra: string;
};

export type StatItem = { label: string; value: string };

export type SummaryView = {
	game: string;
	nickname: string | null;
	level: number | null;
	server: string | null;
	avatar: string | null;
	stats: StatItem[];
	characters: CharacterView[];
	character_count: number | null;
};

export type NotesView = {
	game: string;
	energy_label: string;
	current: number;
	max: number;
	recover_seconds: number;
	extras: StatItem[];
	raw: Record<string, unknown>;
};

export type EndgameFloor = { floor: string; stars: number; max_stars: number };

export type EndgameView = {
	game: string;
	label: string;
	has_data: boolean;
	title: string | null;
	season: number | string | null;
	max_floor: string | null;
	total_stars: number | null;
	total_battles: number | null;
	total_wins: number | null;
	start_time: string | null;
	end_time: string | null;
	floors: EndgameFloor[];
	highlights: StatItem[];
	raw: Record<string, unknown>;
};

export type DiaryCategory = { name: string; amount: number; percentage: number };

export type DiaryView = {
	game: string;
	month: string | null;
	nickname: string | null;
	uid: string;
	primary: { label: string; amount: number };
	secondary: { label: string; amount: number } | null;
	categories: DiaryCategory[];
	raw: Record<string, unknown>;
};

export type SectionResponse<T> = {
	section: string;
	game: string;
	data: T;
};

export type CharactersSection = {
	items: CharacterView[];
	count: number;
};

export type NotesSection = NotesView;
