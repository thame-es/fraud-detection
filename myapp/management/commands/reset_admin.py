from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group

class Command(BaseCommand):
    help = 'Reset or create superuser for admin login'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, default='admin', help='Superuser username')
        parser.add_argument('--password', type=str, default='admin123', help='Superuser password')
        parser.add_argument('--email', type=str, default='admin@fraudshield.com', help='Admin email')

    def handle(self, *args, **options):
        username = options['username']
        password = options['password']
        email = options['email']

        # Delete existing admin user if it exists
        User.objects.filter(username=username, is_superuser=True).delete()

        # Create new superuser
        user = User.objects.create_superuser(
            username=username,
            email=email,
            password=password
        )
        
        # Ensure admin group exists and add user to it
        admin_group, created = Group.objects.get_or_create(name='admin')
        user.groups.add(admin_group)
        user.is_active = True
        user.save()

        self.stdout.write(
            self.style.SUCCESS(
                f'✓ Superuser "{username}" created/reset successfully!\n'
                f'  Username: {username}\n'
                f'  Password: {password}\n'
                f'  Email: {email}\n'
                f'  is_active: True\n\n'
                f'You can now login with these credentials.'
            )
        )
