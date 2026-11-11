class RuleError(Exception):
    """Una regla de negocio impidió la operación.

    `field` indica el campo del formulario relacionado, si lo hay, para
    mostrar el mensaje junto a él.
    """

    def __init__(self, message, field=None):
        super().__init__(message)
        self.message = message
        self.field = field


def show_rule_error(form, error):
    """Muestra el error junto al campo o, si no hay campo, como aviso general."""
    from flask import flash

    field = getattr(form, error.field, None) if error.field else None
    if field is not None:
        field.errors = list(field.errors) + [error.message]
    else:
        flash(error.message, "danger")


def clean_text(value):
    """Quita espacios sobrantes y convierte el texto vacío en None."""
    value = " ".join((value or "").split())
    return value or None
