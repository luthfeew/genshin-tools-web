<script lang="ts">
	let { label, value, hint }: { label: string; value: string | number; hint?: string } = $props();
</script>

<div class="rounded-2xl border border-white/8 bg-white/[0.03] px-4 py-3.5">
	<p class="text-[11px] font-semibold tracking-wider text-mist-400 uppercase">{label}</p>
	<p class="mt-1 text-2xl font-bold text-white">{value}</p>
	{#if hint}<p class="mt-0.5 text-xs text-mist-400">{hint}</p>{/if}
</div>
