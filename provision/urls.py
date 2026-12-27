from django.urls import path

from provision.views import (
    acknowledge_support_file, attach_support_file, download_file, round_submissions, round_submissions_page,
    support_library, support_library_item,
)

urlpatterns = [
    path("file/<int:file_id>/download/", download_file, name="download_file"),
    path("round/<int:round_id>/submissions/", round_submissions, name="round_submissions"),
    path("round/<int:round_id>/submissions/page/", round_submissions_page, name="round_submissions_page"),
    path("support-files/", support_library, name="support_library"),
    path("support-files/<int:support_file_id>/", support_library_item, name="support_library_item"),
    path("round/<int:round_id>/support-files/attach/", attach_support_file, name="attach_support_file"),
    path("support-file-requirement/<int:requirement_id>/acknowledge/", acknowledge_support_file, name="acknowledge_support_file"),
]
