export function formatDateTime(iso: string | null | undefined): string {
	if (!iso) return '-';
	const date = new Date(iso.endsWith('Z') || /[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
	if (Number.isNaN(date.getTime())) return iso;
	return date.toLocaleString('id-ID', {
		day: '2-digit',
		month: 'short',
		year: 'numeric',
		hour: '2-digit',
		minute: '2-digit'
	});
}

export function formatDate(iso: string | null | undefined): string {
	if (!iso) return '-';
	const date = new Date(iso.endsWith('Z') || /[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
	if (Number.isNaN(date.getTime())) return iso;
	return date.toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' });
}

export function timeAgo(iso: string | null | undefined): string {
	if (!iso) return '-';
	const date = new Date(iso.endsWith('Z') || /[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
	const seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
	if (seconds < 60) return 'baru saja';
	if (seconds < 3600) return `${Math.floor(seconds / 60)} menit lalu`;
	if (seconds < 86400) return `${Math.floor(seconds / 3600)} jam lalu`;
	return `${Math.floor(seconds / 86400)} hari lalu`;
}

export function formatCountdown(totalSeconds: number): string {
	const seconds = Math.max(0, Math.floor(totalSeconds));
	const days = Math.floor(seconds / 86400);
	const hours = Math.floor((seconds % 86400) / 3600);
	const minutes = Math.floor((seconds % 3600) / 60);
	if (days > 0) return `${days}h ${hours}j`;
	if (hours > 0) return `${hours}j ${minutes}m`;
	return `${minutes}m`;
}

export function formatNumber(value: number | null | undefined): string {
	if (value === null || value === undefined) return '-';
	return value.toLocaleString('id-ID');
}

export function statusLabel(status: string | null | undefined): string {
	switch (status) {
		case 'ok':
			return 'Terhubung';
		case 'unverified':
			return 'Belum diverifikasi';
		case 'invalid':
			return 'Cookie tidak valid';
		case 'needs_verification':
			return 'Perlu verifikasi';
		case 'authkey_only':
			return 'Authkey saja';
		case 'claimed':
			return 'Diklaim';
		case 'already_claimed':
			return 'Sudah diklaim';
		case 'failed':
			return 'Gagal';
		default:
			return status ?? '-';
	}
}

export function statusTone(status: string | null | undefined): 'good' | 'bad' | 'warn' | 'neutral' {
	switch (status) {
		case 'ok':
		case 'claimed':
		case 'already_claimed':
		case 'done':
			return 'good';
		case 'invalid':
		case 'failed':
			return 'bad';
		case 'needs_verification':
		case 'unverified':
		case 'running':
		case 'pending':
			return 'warn';
		default:
			return 'neutral';
	}
}
