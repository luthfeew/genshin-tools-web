<script lang="ts">
	import type { Snippet } from 'svelte';

	type Kind = 'error' | 'success' | 'info' | 'warning';
	let {
		kind = 'info',
		title,
		message,
		children
	}: { kind?: Kind; title?: string; message?: string; children?: Snippet } = $props();

	const styles: Record<Kind, string> = {
		error: 'border-ember-400/40 bg-ember-400/10 text-ember-400',
		success: 'border-teal-400/40 bg-teal-400/10 text-teal-400',
		info: 'border-sky-400/40 bg-sky-400/10 text-sky-300',
		warning: 'border-gold-400/40 bg-gold-400/10 text-gold-300'
	};
</script>

<div class="rounded-xl border px-4 py-3 text-sm {styles[kind]}" role="alert">
	{#if title}<p class="font-semibold">{title}</p>{/if}
	{#if message}<p class="mt-0.5 opacity-90">{message}</p>{/if}
	{#if children}{@render children()}{/if}
</div>
