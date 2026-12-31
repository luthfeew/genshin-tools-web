<script lang="ts">
	import { goto } from '$app/navigation';
	import Alert from '#lib/components/Alert.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { authApi, errorMessage } from '#lib/api.ts';
	import { auth } from '#lib/auth.svelte.ts';

	let email = $state('');
	let password = $state('');
	let loading = $state(false);
	let error = $state('');

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		error = '';
		loading = true;
		try {
			const user = await authApi.login({ email, password });
			auth.setUser(user);
			await goto('/app');
		} catch (e) {
			error = errorMessage(e);
		} finally {
			loading = false;
		}
	}
</script>

<svelte:head><title>Masuk — Genshin Tools</title></svelte:head>

<div class="flex min-h-screen items-center justify-center px-5 py-10">
	<div class="w-full max-w-md">
		<a href="/" class="mb-6 flex items-center justify-center gap-2.5">
			<span
				class="flex size-10 items-center justify-center rounded-xl bg-gold-400 text-lg font-black text-night-950"
			>
				G
			</span>
			<span class="font-display text-xl font-bold text-white">Genshin Tools</span>
		</a>

		<div class="card-pad">
			<h1 class="text-2xl font-bold text-white">Masuk</h1>
			<p class="mt-1 text-sm text-mist-400">Lanjutkan mengelola koneksi dan analisis akunmu.</p>

			{#if error}
				<div class="mt-4"><Alert kind="error" message={error} /></div>
			{/if}

			<form class="mt-5 space-y-4" onsubmit={submit}>
				<div>
					<label class="label" for="email">Email</label>
					<input
						id="email"
						class="input"
						type="email"
						required
						autocomplete="email"
						placeholder="kamu@email.com"
						bind:value={email}
					/>
				</div>
				<div>
					<label class="label" for="password">Password</label>
					<input
						id="password"
						class="input"
						type="password"
						required
						autocomplete="current-password"
						placeholder="••••••••"
						bind:value={password}
					/>
				</div>
				<button class="btn-primary w-full py-3" type="submit" disabled={loading}>
					{#if loading}<Spinner label="" />{/if}
					Masuk
				</button>
			</form>

			<p class="mt-5 text-center text-sm text-mist-400">
				Belum punya akun? <a class="font-semibold text-gold-300 hover:text-gold-400" href="/register">Daftar</a>
			</p>
		</div>
		<p class="mt-5 text-center text-xs text-mist-400">
			<a href="/legal" class="hover:text-mist-200">Disclaimer & Privasi</a>
		</p>
	</div>
</div>
