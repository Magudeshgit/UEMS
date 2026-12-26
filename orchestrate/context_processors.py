from provision.modules import sidebar_modules


def module_registry(request):
    return {"sidebar_modules": sidebar_modules()}
