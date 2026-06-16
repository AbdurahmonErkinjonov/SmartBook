from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from django.conf import settings
from django.http import HttpResponse


class WhitelistSocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        """
        Intercepts social login before the user is logged in.
        Only allows whitelisted emails. Others get a 403 response.
        """
        from django.contrib.auth import logout as auth_logout

        # Email whitelist check
        email = sociallogin.user.email.lower() if sociallogin.user.email else ""
        allowed_emails = [e.lower() for e in getattr(settings, 'ADMIN_ALLOWED_EMAILS', [])]

        if email not in allowed_emails:
            auth_logout(request)
            request.session.flush()
            response = HttpResponse(
                f"<h1>Kirish taqiqlangan (403)</h1>"
                f"<p>Sizning Google pochtangiz ({email}) ruxsat etilgan adminlar ro'yxatida yo'q.</p>"
                f"<p><a href='/smart723BOOK1616/'>Qaytish</a></p>",
                status=403
            )
            raise ImmediateHttpResponse(response)

    def is_open_for_signup(self, request, sociallogin):
        """
        Prevent signup for non-whitelisted emails.
        """
        email = sociallogin.user.email.lower() if sociallogin.user.email else ""
        allowed_emails = [e.lower() for e in getattr(settings, 'ADMIN_ALLOWED_EMAILS', [])]
        return email in allowed_emails
