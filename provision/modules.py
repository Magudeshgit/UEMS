"""Static registry for organizer modules; modules remain independently optional."""
MODULES = (
    {
        "key": "registration",
        "label": "Registration",
        "scope": "round",
        "model": "RegistrationConfiguration",
        "url_name": "registration_configuration",
        "permission_suffix": "registration_config",
    },
    {
        "key": "jury_panel",
        "label": "Jury Panel",
        "scope": "round",
        "model": "JuryPanelConfiguration",
        "url_name": "jury_panel_list",
        "permission_suffix": "jury_panel",
    },
    {
        "key": "file_submission",
        "label": "File Submission",
        "scope": "round",
        "model": "FileSubmissionManager",
        "url_name": "file_submission_list",
        "permission_suffix": "file_submission",
    },
    {
        "key": "evaluation_template",
        "label": "Evaluation Templates",
        "scope": "event",
        "model": "EvaluationTemplate",
        "url_name": "evaluation_template_list",
        "permission_suffix": "jury_panel",
    },
    {
        "key": "team_configuration",
        "label": "Team Formations",
        "scope": "event",
        "model": "TeamConfiguration",
        "url_name": "team_configuration_list",
        "permission_suffix": "team_configuration",
    },
)


def sidebar_modules():
    return MODULES


def round_modules():
    return tuple(module for module in MODULES if module["scope"] == "round")
