export type GameMeta = {
	key: string;
	name: string;
	short: string;
	accent: string;
	hasWishes: boolean;
	wishLabel: string;
	hasDiary: boolean;
	hasNotes: boolean;
	hasEndgame: boolean;
	endgameLabel: string;
};

export const GAME_META: Record<string, GameMeta> = {
	genshin: {
		key: 'genshin',
		name: 'Genshin Impact',
		short: 'Genshin',
		accent: '#e7bd62',
		hasWishes: true,
		wishLabel: 'Wish',
		hasDiary: true,
		hasNotes: true,
		hasEndgame: true,
		endgameLabel: 'Spiral Abyss'
	},
	hsr: {
		key: 'hsr',
		name: 'Honkai: Star Rail',
		short: 'Star Rail',
		accent: '#9d8cf5',
		hasWishes: true,
		wishLabel: 'Warp',
		hasDiary: true,
		hasNotes: true,
		hasEndgame: true,
		endgameLabel: 'Memory of Chaos'
	},
	hi3: {
		key: 'hi3',
		name: 'Honkai Impact 3rd',
		short: 'Honkai 3rd',
		accent: '#ef7a5a',
		hasWishes: false,
		wishLabel: 'Supply',
		hasDiary: false,
		hasNotes: true,
		hasEndgame: true,
		endgameLabel: 'Abyss'
	},
	zzz: {
		key: 'zzz',
		name: 'Zenless Zone Zero',
		short: 'ZZZ',
		accent: '#56c7b8',
		hasWishes: true,
		wishLabel: 'Signal Search',
		hasDiary: true,
		hasNotes: true,
		hasEndgame: false,
		endgameLabel: ''
	}
};

export const GAME_KEYS = ['genshin', 'hsr', 'hi3', 'zzz'];

export function gameMeta(key: string): GameMeta {
	return (
		GAME_META[key] ?? {
			key,
			name: key,
			short: key,
			accent: '#8b9bb8',
			hasWishes: false,
			wishLabel: '',
			hasDiary: false,
			hasNotes: false,
			hasEndgame: false,
			endgameLabel: ''
		}
	);
}

export const ELEMENT_COLORS: Record<string, string> = {
	pyro: '#ef7a5a',
	hydro: '#4aa8ff',
	anemo: '#5fd6b4',
	electro: '#b083f0',
	dendro: '#8fce4f',
	cryo: '#8fdcf0',
	geo: '#e7bd62',
	physical: '#c9d2e0',
	physical_ice: '#8fdcf0',
	fire: '#ef7a5a',
	ice: '#8fdcf0',
	electric: '#b083f0',
	ether: '#e7bd62',
	frost: '#8fdcf0',
	wind: '#5fd6b4'
};

export function elementColor(element: string): string {
	return ELEMENT_COLORS[(element || '').toLowerCase()] ?? '#8b9bb8';
}

export const WISH_BANNER_NAMES: Record<number, string> = {
	100: 'Novice Wishes',
	200: 'Standard Wish',
	301: 'Character Event Wish',
	302: 'Weapon Event Wish',
	400: 'Character Event Wish',
	500: 'Chronicled Wish',
	1: 'Stellar Warp / Stable Channel',
	2: 'Character Event Warp / Exclusive Channel',
	3: 'Light Cone Event Warp / W-Engine Channel',
	5: 'Bangboo Channel',
	11: 'Character Event Warp',
	12: 'Light Cone Event Warp',
	21: 'Fate Character Warp',
	22: 'Fate Light Cone Warp',
	102: 'Exclusive Rescreening',
	103: 'Reverberation'
};
