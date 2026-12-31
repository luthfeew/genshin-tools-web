<script lang="ts">
	import { statusLabel, statusTone } from '#lib/format.ts';

	let { status }: { status: string | null | undefined } = $props();

	const tones: Record<string, string> = {
		good: 'border-teal-400/30 bg-teal-400/10 text-teal-400',
		bad: 'border-ember-400/30 bg-ember-400/10 text-ember-400',
		warn: 'border-gold-400/30 bg-gold-400/10 text-gold-300',
		neutral: 'border-white/10 bg-white/5 text-mist-300'
	};
</script>

<span class="badge border {tones[statusTone(status)]}">{statusLabel(status)}</span>
