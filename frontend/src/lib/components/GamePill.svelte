<script lang="ts">
	import { gameMeta } from '#lib/games.ts';

	let { game, size = 'md' }: { game: string; size?: 'sm' | 'md' } = $props();
	let meta = $derived(gameMeta(game));
</script>

<span
	class="badge border border-white/10 bg-white/5 {size === 'sm' ? 'px-2 py-0.5 text-[11px]' : ''}"
	style="color: {meta.accent}"
>
	<span class="size-1.5 rounded-full" style="background: {meta.accent}"></span>
	{meta.short}
</span>
