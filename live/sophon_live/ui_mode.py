"""Connection-owned presentation metadata, separate from native model policy."""

MODES = ('debug', 'release')


def validate_mode(value: object) -> str:
    if type(value) is not str or value not in MODES:
        raise ValueError('ui-mode-rejected')
    return value


def select_mode(session: dict, mode: str, *, initial: bool) -> str:
    """Omission keeps the default/selection; only the initial control may override."""
    if 'ui_mode' not in session:
        return mode
    requested = validate_mode(session['ui_mode'])
    if not initial and requested != mode:
        raise ValueError('ui-mode-change-rejected')
    return requested


def presentation(session: dict, mode: str) -> dict:
    """Copy the public envelope without writing UI fields into native config."""
    return dict(session, ui_mode=mode, ui_asr_enabled=mode == 'debug')


def mode_object(pairs: list[tuple[str, object]]) -> dict:
    """Keep legacy JSON decoding except ambiguous duplicate presentation choices."""
    result = {}
    for key, value in pairs:
        if key == 'ui_mode' and key in result:
            raise ValueError('ui-mode-rejected')
        result[key] = value
    return result
