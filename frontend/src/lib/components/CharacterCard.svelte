<script lang="ts">
	import { elementColor } from '#lib/games.ts';
	import type { CharacterView } from '#lib/types.ts';

	let { character }: { character: CharacterView } = $props();
	let broken = $state(false);
	let accent = $derived(elementColor(character.element));
</script>

<div class="flex items-center gap-3 rounded-xl border border-white/8 bg-white/[0.03] p-2.5">
	<div
		class="relative flex size-12 shrink-0 items-center justify-center overflow-hidden rounded-lg text-sm font-bold text-night-950"
		style="background: linear-gradient(135deg, {accent}, rgba(255,255,255,0.55));"
	>
		{#if character.icon && !broken}
			<img
				src={character.icon}
				alt={character.name}
				loading="lazy"
				class="size-full object-cover"
				onerror={() => (broken = true)}
			/>
		{:else}
			{character.name.slice(0, 2).toUpperCase()}
		{/if}
	</div>
	<div class="min-w-0 flex-1">
		<p class="truncate text-sm font-semibold text-white">{character.name}</p>
		<p class="truncate text-xs text-mist-400">
			Lv.{character.level}{#if character.extra} · {character.extra}{/if}
		</p>
	</div>
	<div class="flex flex-col items-end gap-1">
		<span class="text-[11px] font-semibold" style="color: {accent}">
			{character.element ? character.element.replaceAll('_', ' ') : ''}
		</span>
		<span class="text-[11px] text-gold-400">{'★'.repeat(Math.max(1, Math.min(5, character.rarity)))}</span>
	</div>
</div>
