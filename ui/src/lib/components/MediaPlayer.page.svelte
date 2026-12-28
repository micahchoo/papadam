<script lang="ts">
	// Only for a test: a page that gets its recording again from the server
	import MediaPlayer from './MediaPlayer.svelte';
	const { recording }: { recording: { uuid: string; upload: string } } = $props();
</script>

<MediaPlayer src={recording.upload} resumeId={recording.uuid} />
