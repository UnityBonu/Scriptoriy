def role(request):
    from .views import role_of, fullname
    u = request.user
    return {"role": role_of(u) if u.is_authenticated else None, "me_name": fullname(u) if u.is_authenticated else ""}
