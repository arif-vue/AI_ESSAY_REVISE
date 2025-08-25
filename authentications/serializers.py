from rest_framework import serializers
from .models import CustomUser, OTP, UserProfile
from django.contrib.auth import get_user_model, authenticate

User = get_user_model()

class CustomUserSerializer(serializers.ModelSerializer):
    user_profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'email', 'role', 'is_verified', 'user_profile',]
        read_only_fields = ['id', 'is_active', 'is_staff', 'is_superuser']

    def get_user_profile(self, obj):
        try:
            profile = obj.user_profile
            return UserProfileSerializer(profile).data
        except UserProfile.DoesNotExist:
            return None

class CustomUserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True)
    first_name = serializers.CharField(write_only=True, required=True)
    last_name = serializers.CharField(write_only=True, required=True)
    email = serializers.EmailField(required=True)

    class Meta:
        model = User
        fields = ['id', 'email', 'password', 'role', 'first_name', 'last_name']
        extra_kwargs = {
            'email': {'required': True},
            'password': {'required': True}
        }

    def validate(self, data):
        errors = {}
        if not data.get('email'):
            errors['email'] = ['This field is required']
        if not data.get('password'):
            errors['password'] = ['This field is required']
        if not data.get('first_name'):
            errors['first_name'] = ['This field is required']
        if not data.get('last_name'):
            errors['last_name'] = ['This field is required']
        if data.get('email') and User.objects.filter(email=data['email'], is_verified=True).exists():
            errors['email'] = ['A user with this email already exists']
        
        # 🔒 Security: Allow 'student' and 'teacher' roles, but block 'admin'
        if data.get('role') and data.get('role') not in ['student', 'teacher']:
            errors['role'] = ['Only student and teacher roles are allowed during registration']
        
        if errors:
            raise serializers.ValidationError(errors)
        return data

    def create(self, validated_data):
        first_name = validated_data.pop('first_name')
        last_name = validated_data.pop('last_name')
        
        # 🐛 Debug: Print what role is being received
        received_role = validated_data.get('role', 'student')
        print(f"DEBUG: Received role: {received_role}")
        
        User.objects.filter(email=validated_data['email'], is_verified=False).delete()
        user = User.objects.create_user(
            email=validated_data['email'],
            password=validated_data['password'],
            role=received_role
        )
        
        # 🐛 Debug: Print what role was actually saved
        print(f"DEBUG: User created with role: {user.role}")
        
        UserProfile.objects.create(user=user, first_name=first_name, last_name=last_name)
        return user

class OTPSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    otp = serializers.CharField(required=True)

    class Meta:
        model = OTP
        fields = ['id', 'email', 'otp', 'created_at', 'attempts']
        read_only_fields = ['id', 'created_at', 'attempts']

    def validate(self, data):
        errors = {}
        if not data.get('email'):
            errors['email'] = ['This field is required']
        if not data.get('otp'):
            errors['otp'] = ['This field is required']
        if errors:
            raise serializers.ValidationError(errors)
        return data

class UserProfileSerializer(serializers.ModelSerializer):
    # Email is read-only and comes from the user model
    email = serializers.EmailField(source='user.email', read_only=True)
    
    class Meta:
        model = UserProfile
        fields = ['id', 'user', 'first_name', 'last_name', 'email', 'profile_picture', 'phone_number', 'address', 'joined_date']
        read_only_fields = ['id', 'user', 'email', 'joined_date']

    def validate(self, data):
        errors = {}
        if 'first_name' in data and not data['first_name']:
            errors['first_name'] = ['First name cannot be empty']
        if 'last_name' in data and not data['last_name']:
            errors['last_name'] = ['Last name cannot be empty']
        if errors:
            raise serializers.ValidationError(errors)
        return data

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True, required=True)

    def validate(self, data):
        errors = {}
        email = data.get('email')
        password = data.get('password')

        if not email:
            errors['email'] = ['This field is required']
        if not password:
            errors['password'] = ['This field is required']
        if errors:
            raise serializers.ValidationError(errors)

        user = authenticate(email=email, password=password)
        if not user:
            errors['credentials'] = ['Invalid email or password']
            raise serializers.ValidationError(errors)
        if not user.is_active:
            errors['credentials'] = ['Account not verified. Please verify your email with the OTP sent']
            raise serializers.ValidationError(errors)
        return user