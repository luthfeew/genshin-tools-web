<script lang="ts">
	let { label = 'Memuat...' }: { label?: string } = $props();
</script>

<span class="inline-flex items-center gap-2 text-sm text-mist-400">
	<span
		class="inline-block size-4 animate-spin rounded-full border-2 border-white/20 border-t-gold-400"
	></span>
	{#if label}<span>{label}</span>{/if}
</span>
