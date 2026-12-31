<script lang="ts">
	let { name, class: className = 'size-4' }: { name: string; class?: string } = $props();

	const paths: Record<string, string> = {
		home: 'M3 10.5 12 3l9 7.5M5 9.5V21h5v-6h4v6h5V9.5',
		link: 'M10 13a5 5 0 0 0 7.07 0l2-2A5 5 0 0 0 12 4l-1.5 1.5M14 11a5 5 0 0 0-7.07 0l-2 2A5 5 0 0 0 12 20l1.5-1.5',
		sparkles: 'M12 3l1.8 4.9L18.7 9.7l-4.9 1.8L12 16.4l-1.8-4.9L5.3 9.7l4.9-1.8L12 3ZM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15Z',
		wrench: 'M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4 2.6-2.6Z',
		shield: 'M12 3l8 3v6c0 4.5-3.2 7.8-8 9-4.8-1.2-8-4.5-8-9V6l8-3Z',
		logout: 'M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l5-5-5-5M15 12H3',
		plus: 'M12 5v14M5 12h14',
		refresh: 'M21 12a9 9 0 1 1-2.6-6.4M21 4v5h-5',
		trash: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6',
		external: 'M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5',
		share: 'M4 12v7a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-7M12 3v13M7 8l5-5 5 5',
		check: 'M4 12l5 5L20 6',
		clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7v5l3 2',
		users: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
		gift: 'M20 12v9H4v-9M2 7h20v5H2V7ZM12 22V7M12 7H8.5a2.5 2.5 0 0 1 0-5C12 2 12 7 12 7ZM12 7h3.5a2.5 2.5 0 0 0 0-5C12 2 12 7 12 7Z',
		arrow: 'M5 12h14M13 6l6 6-6 6'
	};
</script>

<svg
	class={className}
	viewBox="0 0 24 24"
	fill="none"
	stroke="currentColor"
	stroke-width="1.8"
	stroke-linecap="round"
	stroke-linejoin="round"
	aria-hidden="true"
>
	<path d={paths[name] ?? paths.info ?? ''}></path>
</svg>
