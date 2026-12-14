"""Handlers for filling, resuming and editing a daily entry."""

from datetime import date, datetime
from uuid import UUID

from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from mood_tracker.application.contracts.diary import (
    DayForm,
    GetDay,
)
from mood_tracker.application.contracts.events import GetEventsForDate
from mood_tracker.application.contracts.questionnaires import (
    ListQuestionnaireFields,
    QuestionnaireFieldItem,
)
from mood_tracker.domain.entities import Event, Field, TextConfig, UserProfile
from mood_tracker.domain.enums import (
    DayStatus,
    QuestionnaireFieldRole,
    QuestionnaireKind,
)
from mood_tracker.presentation.screens.day import (
    DayCardScreen,
    DayPromptKind,
    DayValuePromptScreen,
    make_day_value_prompt_view,
)
from mood_tracker.presentation.services import ApplicationServices
from mood_tracker.presentation.state import (
    Diary,
    DiaryTextData,
    PresentationData,
)
from mood_tracker.presentation.utils.callback_query import CallbackQueryWithMessage
from mood_tracker.presentation.utils.update_message import UpdateMainMessage


async def render_after_answer(
    event: Message | CallbackQueryWithMessage,
    state: FSMContext,
    presentation_data: PresentationData,
    profile: UserProfile,
    day_date: date,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
    *,
    instant: datetime,
    create_new: bool = False,
) -> None:
    if (
        await presentation_data.is_sequential_day()
        and day_date == profile.timezone.local_date_at(instant)
    ):
        await continue_sequential(
            event,
            state,
            presentation_data,
            profile,
            day_date,
            services,
            update_main_message,
            create_new=create_new,
        )
    else:
        await render_day(
            event,
            presentation_data,
            profile,
            day_date,
            services,
            update_main_message,
            create_new=create_new,
        )


async def continue_sequential(
    event: Message | CallbackQueryWithMessage,
    state: FSMContext,
    presentation_data: PresentationData,
    profile: UserProfile,
    day_date: date,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
    *,
    create_new: bool = False,
    form: DayForm | None = None,
) -> None:
    if form is None:
        form = await services.get_day().execute(GetDay(profile.id, day_date))
    if form.day is not None and form.day.status is DayStatus.COMPLETE:
        await presentation_data.set_sequential_day(False)
    else:
        if form.next_field is not None:
            await prompt_field(
                event,
                state,
                presentation_data,
                form,
                form.next_field,
                update_main_message,
                create_new=create_new,
                services=services,
            )
            return
    await render_day(
        event,
        presentation_data,
        profile,
        day_date,
        services,
        update_main_message,
        create_new=create_new,
        form=form,
    )


async def render_day(
    event: Message | CallbackQueryWithMessage,
    presentation_data: PresentationData,
    profile: UserProfile,
    day_date: date,
    services: ApplicationServices,
    update_main_message: UpdateMainMessage,
    *,
    create_new: bool = False,
    form: DayForm | None = None,
) -> None:
    await presentation_data.set_day_prompt(None)
    if form is None:
        form = await services.get_day().execute(GetDay(profile.id, day_date))
    events, event_items = await _event_context(profile.id, day_date, services)
    await update_main_message(
        DayCardScreen(form=form, events=events, event_items=event_items),
        create_new=create_new,
    )


async def prompt_field(
    event: Message | CallbackQueryWithMessage,
    state: FSMContext,
    presentation_data: PresentationData,
    form: DayForm,
    field: Field,
    update_main_message: UpdateMainMessage,
    *,
    error: str | None = None,
    create_new: bool = False,
    services: ApplicationServices,
) -> None:
    view = make_day_value_prompt_view(form, field)
    await presentation_data.set_day_prompt(field.id)
    if view.kind is DayPromptKind.TEXT:
        await state.set_state(Diary.waiting_text)
        await presentation_data.write(DiaryTextData(form.day_date, field.id))
    events: tuple[Event, ...] = ()
    event_items: tuple[QuestionnaireFieldItem, ...] = ()
    placement = form.placements[field.id]
    if await presentation_data.is_sequential_day() and (
        placement.role is QuestionnaireFieldRole.DAY_STATE
        or isinstance(field.current_version.config, TextConfig)
    ):
        events, event_items = await _event_context(
            field.user_id, form.day_date, services
        )
    await update_main_message(
        DayValuePromptScreen(
            view=view,
            error=error,
            events=events,
            event_items=event_items,
        ),
        create_new=create_new,
    )


async def _event_context(
    user_id: UUID, day_date: date, services: ApplicationServices
) -> tuple[tuple[Event, ...], tuple[QuestionnaireFieldItem, ...]]:
    events = tuple(
        await services.get_events_for_date().execute(
            GetEventsForDate(user_id, day_date)
        )
    )
    items = (
        tuple(
            await services.list_questionnaire_fields().execute(
                ListQuestionnaireFields(user_id, QuestionnaireKind.EVENT)
            )
        )
        if events
        else ()
    )
    return events, items
