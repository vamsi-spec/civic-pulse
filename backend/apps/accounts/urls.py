from django.urls import path

from . import aadhaar as a
from . import auth_views as v
from . import citizens as c
from . import factor_views as f
from . import session_views as s

urlpatterns = [
    path("login/", v.LoginView.as_view(), name="login"),
    path("login/mfa/", v.MfaLoginView.as_view(), name="login-mfa"),
    path("refresh/", v.RefreshView.as_view(), name="token-refresh"),  # auth plan A1
    path("session/", v.SessionView.as_view(), name="session"),  # auth plan A2
    # auth plan A5: confirming identity again, and my devices
    path("reauth/", s.ReauthView.as_view(), name="reauth"),
    path("reauth/options/", s.ReauthOptionsView.as_view(), name="reauth-options"),
    path("sessions/", s.MySessionsView.as_view(), name="sessions"),
    path("sessions/<int:pk>/", s.MySessionDetailView.as_view(), name="session-detail"),
    path("me/", v.MeView.as_view(), name="me"),
    path("password/change/", v.PasswordChangeView.as_view(), name="password-change"),
    path("password/reset/", v.PasswordResetRequestView.as_view(), name="password-reset"),
    path("password/set/", v.PasswordSetView.as_view(), name="password-set"),
    path("mfa/", v.MfaSetupView.as_view(), name="mfa"),
    # auth plan A4: passkeys and recovery codes
    path("passkeys/", f.PasskeyListView.as_view(), name="passkeys"),
    path("passkeys/options/", f.PasskeyOptionsView.as_view(), name="passkey-options"),
    path("passkeys/<int:pk>/", f.PasskeyDetailView.as_view(), name="passkey-detail"),
    path("recovery-codes/", f.RecoveryCodesView.as_view(), name="recovery-codes"),
    path("login/passkey/options/", f.PasskeyLoginOptionsView.as_view(), name="login-passkey-options"),
    path("login/passkey/", f.PasskeyLoginView.as_view(), name="login-passkey"),
    # government-style sign-in: captcha, SMS code to staff mobiles, citizen registration, DigiLocker
    path("captcha/", v.CaptchaView.as_view(), name="captcha"),
    path("login/sms/", v.StaffSmsCodeView.as_view(), name="login-sms"),
    path("profile/", c.ProfileView.as_view(), name="profile"),
    path("profile/email/", c.EmailCodeView.as_view(), name="profile-email"),
    path("profile/email/verify/", c.EmailVerifyView.as_view(), name="profile-email-verify"),
    path("aadhaar/", a.AadhaarView.as_view(), name="aadhaar"),
    path("aadhaar/start/", a.AadhaarStartView.as_view(), name="aadhaar-start"),
    path("aadhaar/callback/", a.AadhaarCallbackView.as_view(), name="aadhaar-callback"),
    path("logout/", v.LogoutView.as_view(), name="logout"),
    path("logout-all/", v.LogoutAllView.as_view(), name="logout-all"),
    path("otp/", v.OtpRequestView.as_view(), name="otp-request"),
    path("otp/verify/", v.OtpVerifyView.as_view(), name="otp-verify"),
]
