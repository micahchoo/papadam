<script lang="ts">
	import ThingsOfRecording from '#lib/components/ThingsOfRecording.svelte';
	import ToDoList from '#lib/components/ToDoList.svelte';

	/** As the page of a recording: each change brings a new object with the same uuid */
	const { recording }: { recording: { uuid: string; group: { id: number } } } = $props();
</script>

<ToDoList groupId={recording.group.id} mayAdd recording={recording.uuid} />
<ThingsOfRecording uuid={recording.uuid} />
