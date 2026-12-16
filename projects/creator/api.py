import uuid
from django.db import IntegrityError, transaction
from django.db.models import F
from ninja import Router
from ninja.errors import HttpError
from ninja.security import django_auth_is_staff
from core.auth import ProjectTokenAuth
from core.response import success, error
from .models import User, Video, RechargeRequest, Purchase
from .schemas import RegisterIn, LoginIn, RechargeIn, RechargeReverseIn, PurchaseIn
from .services import RechargeReversalError, reverse_recharge

router = Router(tags=['Creator'])
auth = ProjectTokenAuth(User)


# ── Auth ──────────────────────────────────────────────

@router.post('/auth/register', response={201: dict, 400: dict}, auth=None)
def register(request, payload: RegisterIn):
    if len(payload.mobile) != 10 or not payload.mobile.isdigit():
        return 400, error('Mobile must be 10 digits')
    if User.objects.filter(mobile=payload.mobile).exists():
        return 400, error('Mobile number already registered')
    user = User.objects.create(
        first_name=payload.first_name,
        last_name=payload.last_name,
        mobile=payload.mobile,
    )
    return 201, success({'token': user.token, 'user': _user_dict(user)}, 'Registration successful')


@router.post('/auth/login', response={200: dict, 400: dict}, auth=None)
def login(request, payload: LoginIn):
    try:
        user = User.objects.get(mobile=payload.mobile)
    except User.DoesNotExist:
        return 400, error('User not found')
    return 200, success({'token': user.token, 'user': _user_dict(user)}, 'Login successful')


@router.get('/auth/me', response={200: dict}, auth=auth)
def me(request):
    return 200, success(_user_dict(request.project_user))


@router.post('/auth/logout', response={200: dict}, auth=auth)
def logout(request):
    user = request.project_user
    user.token = uuid.uuid4().hex + uuid.uuid4().hex
    user.save()
    return 200, success(message='Logged out successfully')


# ── Videos ────────────────────────────────────────────

@router.get('/videos', response={200: dict}, auth=None)
def list_videos(request, category: str = None):
    qs = Video.objects.filter(is_active=True)
    if category:
        qs = qs.filter(category__iexact=category)
    return 200, success([_video_dict(v) for v in qs])


@router.get('/videos/{video_id}', response={200: dict, 404: dict}, auth=None)
def get_video(request, video_id: int):
    try:
        video = Video.objects.get(id=video_id, is_active=True)
    except Video.DoesNotExist:
        return 404, error('Video not found')
    return 200, success(_video_dict(video))


# ── Recharge ──────────────────────────────────────────

@router.post('/coins/recharge', response={201: dict, 400: dict, 409: dict}, auth=auth)
def recharge(request, payload: RechargeIn):
    if payload.amount <= 0:
        return 400, error('Amount must be greater than 0')
    transaction_id = payload.transaction_id.strip()
    if not transaction_id:
        return 400, error('Transaction ID is required')
    try:
        with transaction.atomic():
            recharge_req = RechargeRequest.objects.create(
                user=request.project_user,
                transaction_id=transaction_id,
                amount=payload.amount,
                status='approved',
            )
            User.objects.filter(pk=request.project_user.pk).update(
                coins=F('coins') + payload.amount,
            )
    except IntegrityError:
        return 409, error('This transaction ID has already been used')

    request.project_user.refresh_from_db(fields=['coins'])
    return 201, success({
        'id': recharge_req.id,
        'amount': recharge_req.amount,
        'status': recharge_req.status,
        'coins': request.project_user.coins,
    }, 'Recharge successful. Coins have been added to your balance.')


@router.post(
    '/coins/recharge/{recharge_id}/reverse',
    response={200: dict, 404: dict, 409: dict},
    auth=django_auth_is_staff,
)
def reverse_recharge_api(request, recharge_id: int, payload: RechargeReverseIn):
    try:
        recharge_req = reverse_recharge(
            recharge_id,
            request.auth,
            payload.reason.strip(),
        )
    except RechargeReversalError as exc:
        return exc.status_code, error(exc.message)

    return 200, success({
        'id': recharge_req.id,
        'status': recharge_req.status,
        'amount': recharge_req.amount,
        'coins': recharge_req.user.coins,
    }, 'Recharge reversed and coins removed.')


# ── Purchases ─────────────────────────────────────────

@router.post('/purchases', response={201: dict, 400: dict}, auth=auth)
def purchase_video(request, payload: PurchaseIn):
    user = request.project_user
    try:
        video = Video.objects.get(id=payload.video_id, is_active=True)
    except Video.DoesNotExist:
        return 400, error('Video not found')
    if Purchase.objects.filter(user=user, video=video).exists():
        return 400, error('You already own this video')
    if user.coins < video.price:
        return 400, error(f'Insufficient coins. Need {video.price}, have {user.coins}')
    user.coins -= video.price
    user.save()
    purchase = Purchase.objects.create(user=user, video=video, coins_spent=video.price)
    return 201, success({
        'purchase_id': purchase.id,
        'coins_remaining': user.coins,
    }, 'Purchase successful')


@router.get('/purchases', response={200: dict}, auth=auth)
def my_purchases(request):
    purchases = Purchase.objects.filter(
        user=request.project_user
    ).select_related('video').order_by('-purchased_at')
    return 200, success([{
        'id': p.id,
        'video': _video_dict(p.video),
        'coins_spent': p.coins_spent,
        'purchased_at': p.purchased_at.isoformat(),
    } for p in purchases])


# ── Helpers ───────────────────────────────────────────

def _user_dict(user):
    return {
        'id': str(user.id),
        'first_name': user.first_name,
        'last_name': user.last_name,
        'mobile': user.mobile,
        'coins': user.coins,
        'created_at': user.created_at.isoformat(),
    }


def _video_dict(video):
    return {
        'id': video.id,
        'title': video.title,
        'description': video.description,
        'instructor': video.instructor,
        'duration': video.duration,
        'category': video.category,
        'price': video.price,
        'youtube_id': video.youtube_id,
    }
