<script lang="ts">
	import { formatCountdown } from '#lib/format.ts';

	let {
		current,
		max,
		label,
		recoverSeconds = 0,
		color = '#e7bd62'
	}: {
		current: number;
		max: number;
		label: string;
		recoverSeconds?: number;
		color?: string;
	} = $props();

	const radius = 42;
	const circumference = 2 * Math.PI * radius;
	let pct = $derived(max > 0 ? Math.max(0, Math.min(100, (current / max) * 100)) : 0);
	let offset = $derived(circumference * (1 - pct / 100));
</script>

<div class="flex items-center gap-5">
	<div class="relative size-28 shrink-0">
		<svg viewBox="0 0 100 100" class="size-full -rotate-90" aria-hidden="true">
			<circle cx="50" cy="50" r={radius} fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="8" />
			<circle
				cx="50"
				cy="50"
				r={radius}
				fill="none"
				stroke={color}
				stroke-width="8"
				stroke-linecap="round"
				stroke-dasharray={circumference}
				stroke-dashoffset={offset}
				class="transition-all duration-700"
			/>
		</svg>
		<div class="absolute inset-0 flex flex-col items-center justify-center">
			<span class="text-xl font-bold text-white">{current}</span>
			<span class="text-[10px] text-mist-400">/ {max}</span>
		</div>
	</div>
	<div class="min-w-0">
		<p class="text-[11px] font-semibold tracking-wider text-mist-400 uppercase">{label}</p>
		{#if current >= max}
			<p class="mt-1 text-sm font-semibold text-teal-400">Penuh</p>
		{:else if recoverSeconds > 0}
			<p class="mt-1 text-sm text-mist-200">
				Penuh dalam <span class="font-semibold text-white">{formatCountdown(recoverSeconds)}</span>
			</p>
		{:else}
			<p class="mt-1 text-sm text-mist-400">Tidak ada waktu pemulihan</p>
		{/if}
	</div>
</div>
