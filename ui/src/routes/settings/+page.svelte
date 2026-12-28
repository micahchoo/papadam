<script lang="ts">
	import { resolve } from '$app/paths';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { uiconfig, stats } from '#lib/api.ts';
	import axios from 'axios';
	import type {
		UIConfig,
		UIConfigProfile,
		UIConfigColorScheme,
		MediaQuality,
		TimeRangeInput
	} from '#lib/api.ts';
	import { currentUser, isAuthenticated, uiConfig } from '#lib/stores.ts';
	import * as m from '#lib/i18n/messages.js';
	import { isLocale } from '#lib/i18n/runtime.js';
	import { LANGUAGES, languages } from '#lib/language.ts';
	import ActivityPanel from '#lib/components/ActivityPanel.svelte';
	import HealthPanel from '#lib/components/HealthPanel.svelte';
	import NumbersLink from '#lib/components/NumbersLink.svelte';
	import UpdatePanel from '#lib/components/UpdatePanel.svelte';

	let saving = $state(false);
	let saved = $state(false);
	let error = $state<string | null>(null);
	let loaded = $state(false);
	/** Else the person sees a form that nobody stores */
	let mayChange = $state(false);

	// Local form state mirroring UIConfig fields
	let brandName = $state('Papad.alt');
	let brandLogoUrl = $state('');
	let primaryColor = $state('#1e3a5f');
	let accentColor = $state('#3b82f6');
	let iconSet = $state('default');
	let profile = $state<UIConfigProfile>('standard');
	let colorScheme = $state<UIConfigColorScheme>('default');
	let language = $state('en');
	let fontScale = $state(1.0);
	let voiceEnabled = $state(false);
	let offlineFirst = $state(false);
	// Player controls
	let skipBackward = $state(10);
	let skipForward = $state(30);
	let showWaveform = $state(false);
	let showTranscript = $state(false);
	let defaultQuality = $state<MediaQuality>('auto');
	// Annotation capabilities
	let allowImages = $state(true);
	let allowAudio = $state(true);
	let allowVideo = $state(true);
	let allowMediaRef = $state(true);
	let timeRangeInput = $state<TimeRangeInput>('slider');
	// Features
	let exhibitEnabled = $state(true);

	function loadFromStore(cfg: UIConfig): void {
		mayChange = cfg.may_change ?? mayChange;
		brandName = cfg.brand_name;
		brandLogoUrl = cfg.brand_logo_url;
		primaryColor = cfg.primary_color;
		accentColor = cfg.accent_color;
		iconSet = cfg.icon_set;
		profile = cfg.profile;
		colorScheme = cfg.color_scheme;
		language = cfg.language;
		fontScale = cfg.font_scale;
		voiceEnabled = cfg.voice_enabled;
		offlineFirst = cfg.offline_first;
		skipBackward = cfg.player_controls.skip_seconds[0];
		skipForward = cfg.player_controls.skip_seconds[1];
		showWaveform = cfg.player_controls.show_waveform;
		showTranscript = cfg.player_controls.show_transcript;
		defaultQuality = cfg.player_controls.default_quality;
		allowImages = cfg.annotations_config.allow_images;
		allowAudio = cfg.annotations_config.allow_audio;
		allowVideo = cfg.annotations_config.allow_video;
		allowMediaRef = cfg.annotations_config.allow_media_ref;
		timeRangeInput = cfg.annotations_config.time_range_input;
		exhibitEnabled = cfg.exhibit_config.enabled;
	}

	onMount(async () => {
		if (!$isAuthenticated) {
			void goto(resolve('auth/login'));
			return;
		}
		// Always new: the copy in the store can be from before the login
		try {
			const { data } = await uiconfig.get();
			uiConfig.set(data);
			loadFromStore(data);
			loaded = true;
		} catch {
			error = m.set_load_failed();
		}
	});

	async function save(): Promise<void> {
		saving = true;
		saved = false;
		error = null;
		try {
			const { data } = await uiconfig.patch({
				brand_name: brandName,
				brand_logo_url: brandLogoUrl,
				primary_color: primaryColor,
				accent_color: accentColor,
				icon_set: iconSet,
				profile,
				color_scheme: colorScheme,
				language,
				font_scale: fontScale,
				voice_enabled: voiceEnabled,
				offline_first: offlineFirst,
				player_controls: {
					skip_seconds: [skipBackward, skipForward],
					show_waveform: showWaveform,
					show_transcript: showTranscript,
					default_quality: defaultQuality
				},
				annotations_config: {
					allow_images: allowImages,
					allow_audio: allowAudio,
					allow_video: allowVideo,
					allow_media_ref: allowMediaRef,
					time_range_input: timeRangeInput
				},
				exhibit_config: { enabled: exhibitEnabled }
			});
			uiConfig.set(data);
			// Apply CSS vars and data attributes immediately so changes are visible without reload
			const root = document.documentElement;
			root.style.setProperty('--brand-primary', data.primary_color);
			root.style.setProperty('--brand-accent', data.accent_color);
			root.style.setProperty('--font-scale', String(data.font_scale));
			root.dataset['profile'] = data.profile;
			root.dataset['colorScheme'] = data.color_scheme;
			if (data.voice_enabled) {
				root.dataset['voice'] = 'true';
			} else {
				delete root.dataset['voice'];
			}
			saved = true;
		} catch (err: unknown) {
			if (axios.isAxiosError(err) && err.response?.data) {
				const data = err.response.data as Record<string, string[] | string>;
				error = typeof data['detail'] === 'string' ? data['detail'] : m.set_not_saved();
			} else {
				error = m.set_not_saved();
			}
		} finally {
			saving = false;
		}
	}
</script>

<svelte:head>
	<title>{m.me_archive()} — {$uiConfig?.brand_name ?? 'Papad.alt'}</title>
</svelte:head>

<div class="mx-auto max-w-2xl p-6">
	<h1 class="mb-6 font-heading text-3xl font-bold tracking-tight">{m.me_archive()}</h1>

	{#if error}
		<p class="mb-4 border border-red-300 bg-red-50 px-4 py-2 font-body text-sm text-red-700">
			{error}
		</p>
	{/if}
	{#if saved}
		<p class="mb-4 border border-green-300 bg-green-50 px-4 py-2 font-body text-sm text-green-700">
			{m.set_saved()}
		</p>
	{/if}

	{#if $currentUser?.is_superuser}
		<HealthPanel />
		<UpdatePanel />
	{/if}
	<div class="tools">
		{#if mayChange}
			<details open={$currentUser?.is_superuser !== true}>
				<summary>{m.set_site()}</summary>
				{#if !loaded && !error}
					<p class="mb-4 font-body text-sm text-gray-500">{m.activity_loading()}</p>
				{/if}

				<form
					onsubmit={(e) => {
						e.preventDefault();
						void save();
					}}
					class="space-y-5"
				>
					<!-- Branding -->
					<fieldset class="card p-5">
						<legend class="float-left mb-3 w-full text-lg font-semibold">{m.set_brand()}</legend>
						<div class="clear-both"></div>

						<label class="mb-3 block">
							<span class="font-body text-sm text-gray-700">{m.set_name()}</span>
							<input
								type="text"
								bind:value={brandName}
								maxlength="100"
								class="field mt-1 block w-full"
							/>
						</label>

						<label class="mb-3 block">
							<span class="font-body text-sm text-gray-700">{m.set_logo()}</span>
							<input
								type="url"
								bind:value={brandLogoUrl}
								maxlength="500"
								placeholder="https://example.com/logo.png"
								class="field mt-1 block w-full"
							/>
						</label>

						<div class="flex gap-4">
							<label class="block flex-1">
								<span class="font-body text-sm text-gray-700">{m.set_colour_main()}</span>
								<input
									type="color"
									bind:value={primaryColor}
									class="mt-1 block h-10 w-full cursor-pointer border border-line"
								/>
							</label>
							<label class="block flex-1">
								<span class="font-body text-sm text-gray-700">{m.set_colour_second()}</span>
								<input
									type="color"
									bind:value={accentColor}
									class="mt-1 block h-10 w-full cursor-pointer border border-line"
								/>
							</label>
						</div>
					</fieldset>

					<!-- Interaction profile -->
					<fieldset class="card p-5">
						<legend class="float-left mb-3 w-full text-lg font-semibold">{m.set_look()}</legend>
						<div class="clear-both"></div>

						<label class="mb-3 block">
							<span class="font-body text-sm text-gray-700">{m.set_profile()}</span>
							<select bind:value={profile} class="field mt-1 block w-full">
								<option value="standard">{m.set_profile_standard()}</option>
								<option value="icon">{m.set_profile_icon()}</option>
								<option value="voice">{m.set_profile_voice()}</option>
								<option value="high-contrast">{m.set_contrast()}</option>
							</select>
						</label>

						<label class="mb-3 block">
							<span class="font-body text-sm text-gray-700">{m.set_scheme()}</span>
							<select bind:value={colorScheme} class="field mt-1 block w-full">
								<option value="default">{m.set_usual()}</option>
								<option value="warm">{m.set_warm()}</option>
								<option value="cool">{m.set_cool()}</option>
								<option value="high-contrast">{m.set_contrast()}</option>
							</select>
						</label>

						<label class="mb-3 block">
							<span class="font-body text-sm text-gray-700">{m.settings_language()}</span>
							<select bind:value={language} class="field mt-1 block w-full">
								{#each languages as tag}
									<option value={tag}>{LANGUAGES[tag]}</option>
								{/each}
								{#if !isLocale(language)}
									<option value={language}>{language}</option>
								{/if}
							</select>
						</label>

						<label class="mb-3 block">
							<span class="font-body text-sm text-gray-700">
								{m.set_letters({ size: `${Math.round(fontScale * 100)}%` })}
							</span>
							<input
								type="range"
								bind:value={fontScale}
								min="0.8"
								max="2.0"
								step="0.1"
								class="mt-1 block w-full"
							/>
						</label>

						<label class="block">
							<span class="font-body text-sm text-gray-700">{m.set_icons()}</span>
							<input
								type="text"
								bind:value={iconSet}
								maxlength="200"
								placeholder="default"
								class="field mt-1 block w-full"
							/>
						</label>
					</fieldset>

					<!-- Accessibility -->
					<fieldset class="card p-5">
						<legend class="float-left mb-3 w-full text-lg font-semibold">{m.set_help()}</legend>
						<div class="clear-both"></div>

						<label class="flex items-center gap-3">
							<input type="checkbox" bind:checked={voiceEnabled} class="h-4 w-4" />
							<span class="font-body text-sm text-gray-700">{m.set_voice()}</span>
						</label>

						<label class="mt-3 flex items-center gap-3">
							<input type="checkbox" bind:checked={offlineFirst} class="h-4 w-4" />
							<span class="font-body text-sm text-gray-700">{m.set_offline()}</span>
						</label>
					</fieldset>

					<!-- Player controls -->
					<fieldset class="card p-5">
						<legend class="float-left mb-3 w-full text-lg font-semibold">{m.set_player()}</legend>
						<div class="clear-both"></div>

						<div class="mb-3 flex gap-4">
							<label class="block flex-1">
								<span class="font-body text-sm text-gray-700">
									{m.set_back({ seconds: String(skipBackward) })}
								</span>
								<input
									type="range"
									bind:value={skipBackward}
									min="5"
									max="60"
									step="5"
									class="mt-1 block w-full"
								/>
							</label>
							<label class="block flex-1">
								<span class="font-body text-sm text-gray-700">
									{m.set_forward({ seconds: String(skipForward) })}
								</span>
								<input
									type="range"
									bind:value={skipForward}
									min="5"
									max="60"
									step="5"
									class="mt-1 block w-full"
								/>
							</label>
						</div>

						<label class="mb-3 block">
							<span class="font-body text-sm text-gray-700">{m.set_quality()}</span>
							<select bind:value={defaultQuality} class="field mt-1 block w-full">
								<option value="auto">{m.set_quality_auto()}</option>
								<option value="low">{m.set_low()}</option>
								<option value="medium">{m.set_medium()}</option>
								<option value="high">{m.set_high()}</option>
							</select>
						</label>

						<label class="flex items-center gap-3">
							<input type="checkbox" bind:checked={showWaveform} class="h-4 w-4" />
							<span class="font-body text-sm text-gray-700">{m.set_waveform()}</span>
						</label>

						<label class="mt-3 flex items-center gap-3">
							<input type="checkbox" bind:checked={showTranscript} class="h-4 w-4" />
							<span class="font-body text-sm text-gray-700">{m.set_transcript()}</span>
						</label>
					</fieldset>

					<!-- Annotation capabilities -->
					<fieldset class="card p-5">
						<legend class="float-left mb-3 w-full text-lg font-semibold">{m.set_notes()}</legend>
						<div class="clear-both"></div>

						<p class="mb-2 font-body text-xs text-gray-500">{m.set_may_hold()}</p>
						<label class="flex items-center gap-3">
							<input type="checkbox" bind:checked={allowImages} class="h-4 w-4" />
							<span class="font-body text-sm text-gray-700">{m.set_pictures()}</span>
						</label>
						<label class="mt-2 flex items-center gap-3">
							<input type="checkbox" bind:checked={allowAudio} class="h-4 w-4" />
							<span class="font-body text-sm text-gray-700">{m.set_sound()}</span>
						</label>
						<label class="mt-2 flex items-center gap-3">
							<input type="checkbox" bind:checked={allowVideo} class="h-4 w-4" />
							<span class="font-body text-sm text-gray-700">{m.set_video()}</span>
						</label>
						<label class="mt-2 flex items-center gap-3">
							<input type="checkbox" bind:checked={allowMediaRef} class="h-4 w-4" />
							<span class="font-body text-sm text-gray-700">{m.set_other_recording()}</span>
						</label>
					</fieldset>

					<!-- Features -->
					<fieldset class="card p-5">
						<legend class="float-left mb-3 w-full text-lg font-semibold">{m.set_parts()}</legend>
						<div class="clear-both"></div>

						<label class="flex items-center gap-3">
							<input type="checkbox" bind:checked={exhibitEnabled} class="h-4 w-4" />
							<span class="font-body text-sm text-gray-700">{m.set_exhibits()}</span>
						</label>
					</fieldset>

					<button type="submit" disabled={saving || !loaded} class="btn btn-main w-full">
						{saving ? m.set_storing() : m.edit_save()}
					</button>
				</form>
			</details>
		{/if}
		{#if $currentUser?.is_superuser}
			<NumbersLink />
			<ActivityPanel
				title={m.activity_site_title()}
				sources={[
					{ label: m.activity_recordings(), load: stats.siteMedia },
					{ label: m.activity_notes(), load: stats.siteNotes },
					{ label: m.activity_people(), load: stats.sitePeople },
					{ label: m.activity_collections(), load: stats.siteGroups }
				]}
			/>
			<p><a href={resolve('settings/wall')}>{m.wall_title()}</a></p>
			<p><a href={resolve('me/helped')}>{m.nums_helped()}</a></p>
		{/if}
	</div>
</div>
