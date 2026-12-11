from email.message import EmailMessage

from django.contrib import messages
from django.http import HttpResponse, request
from django.shortcuts import redirect, render,get_object_or_404
from .forms import RegistrationForm,UserForm,UserProfileForm
from .models import Account, UserProfile
from Orders.models import Order,OrderProduct
from django.contrib import auth
from django.contrib.auth.decorators import login_required

# Verification email
from django.contrib.sites.shortcuts import get_current_site
from django.template.loader import render_to_string
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.core.mail import EmailMessage,send_mail,EmailMultiAlternatives
from django.conf import settings

from Cart.views import _cart_id
from Cart.models import Cart,CartItem
import requests

# Create your views here.
def register(request):
    if request.method == 'POST':

        email = request.POST.get('email', '').strip()

        # Check duplicate email
        if Account.objects.filter(email__iexact=email).exists():
            messages.error(request, "Account with this Email already exists.")
            return redirect('register')

        form = RegistrationForm(request.POST)

        if form.is_valid():

            first_name = form.cleaned_data['first_name']
            last_name = form.cleaned_data['last_name']
            phone_number = form.cleaned_data['phone_number']
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']

            username = email.split('@')[0]

            # Check duplicate username
            if Account.objects.filter(username=username).exists():

                messages.error(
                    request,
                    "This username is already taken. Please choose a different username."
                )

            else:
                user = Account.objects.create_user(
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    username=username,
                    password=password
                )

                user.phone_number = phone_number
                user.save()

                #Create User Profile
                profile = UserProfile()
                profile.user_id = user.id
                profile.profile_picture = 'default/default-user.jfif'
                profile.save()


                #USER ACTIVATION
                current_site = get_current_site(request)
                mail_subject = 'Please activate your account'
                message = render_to_string('accounts/account_verification_email.html', {
                    'user': user,
                    'domain': current_site,
                    'uid': urlsafe_base64_encode(force_bytes(user.pk)),
                    'token': default_token_generator.make_token(user),
                })
                
                to_email = email
                send_email = EmailMessage(mail_subject,message,settings.DEFAULT_FROM_EMAIL,[email])

                send_email.content_subtype = 'html'

                try:
                    result = send_email.send(fail_silently=False)

                    if result == 1:
                        messages.success(request,"Verification email sent successfully. Please check your inbox.")
                        return redirect('/accounts/login/?command=verification&email=' + email)

                except Exception as e:
                    print("EMAIL ERROR:", repr(e))
                    messages.error(request,"Unable to send verification email. Please try again.")
                    return redirect('register')

    else:
        form = RegistrationForm()

    context = {
        'form': form
    }

    return render(request, 'accounts/register.html', context)

def login(request):
    if request.method == 'POST':
        email    = request.POST.get('email')
        password = request.POST.get('password')
        user     = auth.authenticate(email=email, password=password)
        if user is not None:
            try:
                cart = Cart.objects.get(cart_id= _cart_id(request))
                is_cart_item_exists = CartItem.objects.filter(cart=cart).exists()
                if is_cart_item_exists:
                    cart_item = CartItem.objects.filter(cart=cart)

                    #Getting the product variation by cart id.
                    product_variation = []
                    for item in cart_item:
                        variation = item.variation.all()
                        product_variation.append(list(variation))

                    # Get the cart items from the user to access his product variation
                    cart_item = CartItem.objects.filter(user=user)
                    ex_ver_list = []
                    id = []  
                    for item in cart_item:
                        existing_variation = item.variation.all()
                        ex_ver_list.append(list(existing_variation))
                        id.append(item.id)

                    for pr in product_variation:
                        if pr in ex_ver_list:
                            index = ex_ver_list.index(pr)
                            item_id = id[index]
                            item = CartItem.objects.get(id = item_id)
                            item.quantity +=1
                            item.user = user
                            item.save()
                        else:
                            cart_item = CartItem.objects.filter(cart=cart)
                            for item in cart_item:
                                item.user = user
                                item.save()    
            except:
                pass            
            auth.login(request, user)
            messages.success(request, "You are now logged in.")
            url = request.META.get('HTTP_REFERER')
            try:
                query  = requests.utils.urlparse(url).query
                params = dict(x.split('=')for x in query.split('&'))
                if 'next' in params:
                    nextPage = params['next']
                    return redirect(nextPage)
            except:
                return redirect('dashboard')  # Redirect to the home page after successful login
        else:
            messages.error(request, "Invalid email or password. Please try again.")
    return render(request,'accounts/login.html')

@login_required
def logout(request):
    auth.logout(request)
    messages.success(request, "You have been logged out successfully.")
    return redirect('login')  # Redirect to the login page after logout

def activate(request,uidb64,token):
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = Account._default_manager.get(pk=uid)
    except(TypeError, ValueError, OverflowError, Account.DoesNotExist):
        user = None
    if user is not None and default_token_generator.check_token(user,token):
        user.is_active = True
        user.save()
        messages.success(request,"Congratulations! Your account is activated.")
        return redirect('login')
    else:
        messages.error(request,"Invalid activation link")
        return redirect('register')

def dashboard(request):
    order = Order.objects.order_by('-created_at').filter(user_id=request.user.id,is_ordered=True)
    userprofile = UserProfile.objects.get(user_id=request.user.id)
    context ={
       'order':order,
       'userprofile':userprofile,
    }
    return render(request, 'accounts/dashboard.html', context)   

def forgotpassword(request):

    if request.method == 'POST':

        email = request.POST.get('email', '').strip()

        user = Account.objects.filter(email__iexact=email).first()

        if user:

            current_site = get_current_site(request)

            mail_subject = 'Reset Your Password'

            message = render_to_string(
                'accounts/reset_password_email.html',
                {
                    'user': user,
                    'domain': current_site.domain,
                    'uid': urlsafe_base64_encode(force_bytes(user.pk)),
                    'token': default_token_generator.make_token(user),
                }
            )

            to_email = email

            send_email = EmailMessage(
                mail_subject,
                message,
                settings.DEFAULT_FROM_EMAIL,
                [to_email]
            )

            send_email.content_subtype = 'html'

            try:
                result = send_email.send(fail_silently=False)

                print("PASSWORD RESET EMAIL RESULT:", result)

                if result == 1:
                    messages.success(
                        request,
                        "Password reset email has been sent to your email address."
                    )
                else:
                    messages.error(request, "Unable to send password reset email.")

            except Exception as e:
                print("PASSWORD RESET EMAIL ERROR:", repr(e))
                messages.error(request, "Unable to send password reset email.")

            return redirect('login')

        else:
            messages.error(request, "Account with this email does not exist.")
            return redirect('forgotpassword')

    return render(request, 'accounts/forgotpassword.html')

def reset_password_validate(request, uidb64, token):
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = Account._default_manager.get(pk=uid)
    except(TypeError, ValueError, OverflowError, Account.DoesNotExist):
        user = None
    if user is not None and default_token_generator.check_token(user, token):
        request.session['uid'] = uid
        messages.success(request, "Please reset your password.")
        return redirect('resetPassword')
    else:
        messages.error(request, "The password reset link is invalid or has expired.")
        return redirect('login') 



def resetPassword(request):
    if request.method == 'POST':
        password = request.POST['password']
        confirm_password = request.POST['confirm_password']

        if password == confirm_password:
            uid = request.session.get('uid')
            user = Account.objects.get(pk=uid)
            user.set_password(password)
            user.save()
            messages.success(request, 'Password reset successful')
            return redirect('login')
        else:
            messages.error(request, 'Passwords do not match!')
            return redirect('resetPassword')
    else:
        return render(request, 'accounts/resetPassword.html')             

def my_orders(request):
    orders = Order.objects.filter(user=request.user, is_ordered=True).order_by('-created_at')
    context = {
        'orders': orders,
    }
    return render(request, 'accounts/my_orders.html', context)

def edit_profile(request):
    user_profile = get_object_or_404(UserProfile, user=request.user)

    if request.method == 'POST':
        user_form = UserForm(request.POST, instance=request.user)
        profile_form = UserProfileForm(request.POST, request.FILES, instance=user_profile)
        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, 'Your profile has been updated successfully.')
            return redirect('edit_profile')
    else:
        user_form = UserForm(instance=request.user)
        profile_form = UserProfileForm(instance=user_profile)
    context = {
        'user_form': user_form,
        'profile_form': profile_form,
        'user_profile': user_profile,
    }
    return render(request, 'accounts/edit_profile.html', context)

def change_password(request): 
    if request.method == 'POST':
        current_password = request.POST['current_password']
        new_password = request.POST['new_password']
        confirm_password = request.POST['confirm_password']

        user = Account.objects.get(username__exact=request.user.username)

        if new_password == confirm_password:
            success = user.check_password(current_password)
            if success:
                user.set_password(new_password)
                user.save()
                # auth.logout(request)
                messages.success(request, 'Password updated successfully.')
                return redirect('change_password')
            else:
                messages.error(request, 'Please enter valid current password.')
                return redirect('change_password')
        else:
            messages.error(request, 'Password does not match!')
            return redirect('change_password')
    return render(request, 'accounts/change_password.html')   
                

def order_detail(request,order_number):
    order_detail = OrderProduct.objects.filter(order__order_number=order_number)
    order = Order.objects.get(order_number=order_number)
    subtotal = 0
    for item in order_detail:
        subtotal += item.product_price * item.quantity
    context = {
        'order_detail': order_detail,
        'order': order,
        'subtotal': subtotal,
    }
    return render(request, 'accounts/order_detail.html', context)                       

            
