from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from apps.task.serializers import TaskSerializer

def notify_task_update(task):
    channel_layer = get_channel_layer()
    data = {
        "type": "task_updated",
        "task": TaskSerializer(task).data,
    }
    group_name = f"project_{task.column.project.id}"

    async_to_sync(channel_layer.group_send)(
        group_name,
        {
            "type": "send_task_event",
            "data": data,
        }
    )



def notify_project_reload(project_id: int):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        f"project_{project_id}",
        {
            "type": "send_task_event",
            "data": {
                "type": "project_reload"
            }
        }
    )
