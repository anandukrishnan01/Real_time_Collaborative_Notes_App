from django.db.models import Max


def get_auto_id(model, field_name='auto_id'):
    """Generate a sequential auto_id for any model."""
    latest_auto = model.objects.aggregate(Max(field_name))
    max_value = latest_auto.get(field_name + '__max')
    return (max_value + 1) if max_value else 1


def generate_serializer_errors(errors):
    """Return a readable string for serializer validation errors."""
    message = ""
    for key, values in errors.items():
        joined = ",".join(values)
        message += f"{key}: {joined} | "
    return message[:-3]


def create_response_data(statuscode, title, data, errors, message):
    """Standard API response format."""
    return {
        'statuscode': statuscode,
        'title': title,
        'data': data,
        'errors': errors,
        'message': message,
    }
