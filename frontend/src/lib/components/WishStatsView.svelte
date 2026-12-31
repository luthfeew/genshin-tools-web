<script lang="ts">
	import { formatDate, formatDateTime, formatNumber } from '#lib/format.ts';
	import { gameMeta } from '#lib/games.ts';
	import type { BannerStats, FiveStarPull, WishStats } from '#lib/types.ts';
	import StatCard from './StatCard.svelte';

	let { stats }: { stats: WishStats } = $props();

	let meta = $derived(gameMeta(stats.game));

	function pityPct(banner: BannerStats): number {
		if (!banner.hard_pity) return 0;
		return Math.min(100, Math.round((banner.pity / banner.hard_pity) * 100));
	}

	function featuredLabel(pull: FiveStarPull): { text: string; cls: string } | null {
		if (pull.featured === true)
			return { text: 'Featured', cls: 'border-teal-400/30 bg-teal-400/10 text-teal-400' };
		if (pull.featured === false)
			return { text: 'Kalah 50/50', cls: 'border-ember-400/30 bg-ember-400/10 text-ember-400' };
		return null;
	}

	let rate = $derived(
		stats.total > 0 ? ((stats.five_star_count / stats.total) * 100).toFixed(2) : '0.00'
	);
</script>

{#if stats.total === 0}
	<div class="card-pad text-center">
		<p class="text-base font-semibold text-white">Belum ada data {meta.wishLabel}</p>
		<p class="mx-auto mt-1 max-w-md text-sm text-mist-400">
			Impor riwayat {meta.wishLabel} terlebih dahulu. Data yang sudah diimpor akan tersimpan dan
			bisa dianalisis kapan pun tanpa mengambil ulang dari HoYoLAB.
		</p>
	</div>
{:else}
	<div class="space-y-5">
		<div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
			<StatCard label="Total Pull" value={formatNumber(stats.total)} />
			<StatCard label="Bintang 5" value={formatNumber(stats.five_star_count)} />
			<StatCard label="Bintang 4" value={formatNumber(stats.four_star_count)} />
			<StatCard label="Rasio 5★" value="{rate}%" hint="5★ per total pull" />
		</div>

		<div class="grid gap-4 xl:grid-cols-2">
			{#each stats.banners as banner (banner.banner_type)}
				<section class="card p-5">
					<div class="flex flex-wrap items-start justify-between gap-2">
						<div>
							<h3 class="text-base font-bold text-white">{banner.banner_name}</h3>
							<p class="mt-0.5 text-xs text-mist-400">
								{formatNumber(banner.total)} pull · {formatNumber(banner.four_star_count)} bintang 4
							</p>
						</div>
						<span
							class="badge border border-gold-400/25 bg-gold-400/10 text-gold-300"
							title="Jumlah pull sejak bintang 5 terakhir"
						>
							Pity {banner.pity}/{banner.hard_pity}
						</span>
					</div>

					<div class="mt-4">
						<div class="relative h-2.5 w-full overflow-hidden rounded-full bg-white/8">
							<div
								class="h-full rounded-full transition-all duration-500 {banner.pity >= banner.pity_soft_threshold
									? 'bg-gold-400'
									: 'bg-teal-400'}"
								style="width: {pityPct(banner)}%"
							></div>
						</div>
						<div class="mt-1 flex justify-between text-[11px] text-mist-400">
							<span>Soft pity ±{banner.pity_soft_threshold}</span>
							<span>
								{#if banner.pity >= banner.pity_soft_threshold}
									<span class="text-gold-300">Sudah masuk soft pity</span>
								{:else}
									{Math.max(0, banner.pity_soft_threshold - banner.pity)} pull lagi ke soft pity
								{/if}
							</span>
						</div>
					</div>

					{#if banner.featured_win_rate !== null}
						<div class="mt-4 grid grid-cols-3 gap-2 text-center">
							<div class="rounded-lg bg-white/[0.04] px-2 py-2">
								<p class="text-[11px] text-mist-400">50/50 Menang</p>
								<p class="text-sm font-bold text-teal-400">{banner.featured_wins}</p>
							</div>
							<div class="rounded-lg bg-white/[0.04] px-2 py-2">
								<p class="text-[11px] text-mist-400">Kalah</p>
								<p class="text-sm font-bold text-ember-400">{banner.featured_losses}</p>
							</div>
							<div class="rounded-lg bg-white/[0.04] px-2 py-2">
								<p class="text-[11px] text-mist-400">Win rate</p>
								<p class="text-sm font-bold text-gold-300">{banner.featured_win_rate}%</p>
							</div>
						</div>
					{/if}

					{#if banner.average_five_star_pulls !== null}
						<p class="mt-3 text-xs text-mist-400">
							Rata-rata <span class="font-semibold text-mist-200">{banner.average_five_star_pulls}</span> pull per bintang 5
						</p>
					{/if}

					{#if banner.five_stars.length > 0}
						<ul class="mt-3 space-y-1.5">
							{#each [...banner.five_stars].reverse() as pull, index (pull.id)}
								{@const badge = featuredLabel(pull)}
								<li
									class="flex items-center gap-2.5 rounded-lg border border-white/8 bg-night-900/60 px-3 py-2"
								>
									<span class="w-6 text-center text-xs font-semibold text-mist-400">
										{banner.five_stars.length - index}
									</span>
									<span class="text-gold-400">★</span>
									<span class="min-w-0 flex-1 truncate text-sm font-semibold text-white">{pull.name}</span>
									{#if badge}
										<span class="badge border {badge.cls} hidden sm:inline-flex">{badge.text}</span>
									{/if}
									<span class="text-xs text-mist-300">{pull.pulls} pull</span>
									<span class="hidden text-[11px] text-mist-400 md:inline">{formatDate(pull.time)}</span>
								</li>
							{/each}
						</ul>
					{:else}
						<p class="mt-4 text-sm text-mist-400">Belum ada bintang 5 di banner ini.</p>
					{/if}
				</section>
			{/each}
		</div>

		<section class="card overflow-hidden">
			<div class="flex items-center justify-between border-b border-white/8 px-5 py-4">
				<h3 class="text-base font-bold text-white">Riwayat Bintang 5</h3>
				<span class="text-xs text-mist-400">{stats.five_stars.length} bintang 5</span>
			</div>
			<div class="scrollbar-thin overflow-x-auto">
				<table class="table-base">
					<thead>
						<tr>
							<th>Nama</th>
							<th>Banner</th>
							<th class="text-right">Pull</th>
							<th>Status</th>
							<th>Waktu</th>
						</tr>
					</thead>
					<tbody>
						{#each stats.five_stars as pull (pull.id)}
							{@const badge = featuredLabel(pull)}
							<tr>
								<td class="font-semibold text-white">
									<span class="mr-1 text-gold-400">★</span>{pull.name}
								</td>
								<td class="text-mist-300">{pull.banner_name ?? '-'}</td>
								<td class="text-right font-semibold text-mist-200">{pull.pulls}</td>
								<td>
									{#if badge}
										<span class="badge border {badge.cls}">{badge.text}</span>
									{:else}
										<span class="text-mist-400">-</span>
									{/if}
								</td>
								<td class="whitespace-nowrap text-xs text-mist-400">{formatDateTime(pull.time)}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</section>
	</div>
{/if}
