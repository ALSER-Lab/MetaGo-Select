from django.db import models
from django.contrib.auth.models import AbstractUser

class User(AbstractUser):
    """Custom user model that extends the default Django AbstractUser. 
    
        This model can be extended in the future to include additional fields
    """

    email=models.EmailField(unique=True)

    is_verified = models.BooleanField(default=False)
    subscription_tier= models.CharField(max_length=50, default="free")

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.email