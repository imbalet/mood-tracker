from mood_tracker.presentation.handlers import fields_router


def test_fields_router_includes_all_management_flows() -> None:
    assert {router.name for router in fields_router.sub_routers} == {
        "fields_display",
        "fields_defaults",
        "fields_placement",
        "fields_rename",
        "fields_form",
        "fields_ordering",
        "fields_overview",
    }


def test_all_fields_handlers_are_registered_once() -> None:
    handlers = [
        handler.callback.__name__
        for router in fields_router.sub_routers
        for observer in (router.message, router.callback_query)
        for handler in observer.handlers
    ]
    for name in (
        "save_renamed_field",
        "change_default",
        "choose_default_option",
        "delete_field",
        "change_questionnaire_placement",
        "save_palette",
    ):
        assert handlers.count(name) == 1
