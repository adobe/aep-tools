# Copyright 2022 Adobe. All rights reserved.
# This file is licensed to you under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License. You may obtain a copy
# of the License at http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR REPRESENTATIONS
# OF ANY KIND, either express or implied. See the License for the specific language
# governing permissions and limitations under the License.
#!/usr/bin/env python3
"""
Test script for AEP authentication
Run this to verify your authentication setup before starting the full collector
"""

import os
import sys

# Add collector directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'collector'))

def test_authentication():
    """Test AEP authentication configuration"""
    print("=" * 70)
    print("AEP Authentication Test")
    print("=" * 70)
    print()
    
    # Check environment variables
    print("1. Checking environment variables...")
    print("-" * 70)
    
    required_vars = {
        "AEP_API_URL": os.getenv("AEP_API_URL"),
        "AEP_ORG_ID": os.getenv("AEP_ORG_ID"),
        "AEP_API_KEY": os.getenv("AEP_API_KEY"),
        "AEP_SANDBOX": os.getenv("AEP_SANDBOX"),
    }
    
    for var, value in required_vars.items():
        status = "✅" if value else "❌"
        display_value = value[:30] + "..." if value and len(value) > 30 else value or "NOT SET"
        print(f"  {status} {var}: {display_value}")
    
    print()
    
    # Check authentication method
    print("2. Detecting authentication method...")
    print("-" * 70)
    
    has_manual = os.getenv("AEP_BEARER_TOKEN")
    has_oauth = os.getenv("AEP_CLIENT_ID") and os.getenv("AEP_CLIENT_SECRET")
    has_jwt = os.getenv("AEP_TECHNICAL_ACCOUNT_ID") and (
        os.getenv("AEP_PRIVATE_KEY") or os.getenv("AEP_PRIVATE_KEY_FILE")
    )
    
    if has_manual:
        print("  ✅ Manual Bearer Token detected")
        print(f"     Token: {os.getenv('AEP_BEARER_TOKEN')[:30]}...")
    else:
        print("  ⚪ Manual Bearer Token: Not configured")
    
    if has_oauth:
        print("  ✅ OAuth Server-to-Server detected")
        print(f"     Client ID: {os.getenv('AEP_CLIENT_ID')}")
        print(f"     Client Secret: {os.getenv('AEP_CLIENT_SECRET')[:10]}...")
    else:
        print("  ⚪ OAuth Server-to-Server: Not configured")
    
    if has_jwt:
        print("  ✅ JWT Service Account detected")
        print(f"     Technical Account: {os.getenv('AEP_TECHNICAL_ACCOUNT_ID')}")
        if os.getenv("AEP_PRIVATE_KEY"):
            print(f"     Private Key: Inline (length: {len(os.getenv('AEP_PRIVATE_KEY'))} chars)")
        else:
            print(f"     Private Key File: {os.getenv('AEP_PRIVATE_KEY_FILE')}")
    else:
        print("  ⚪ JWT Service Account: Not configured")
    
    print()
    
    if not (has_manual or has_oauth or has_jwt):
        print("❌ ERROR: No authentication method configured!")
        print()
        print("Please configure ONE of the following in your .env file:")
        print("  1. AEP_BEARER_TOKEN (manual token)")
        print("  2. AEP_CLIENT_ID + AEP_CLIENT_SECRET (OAuth)")
        print("  3. AEP_TECHNICAL_ACCOUNT_ID + AEP_PRIVATE_KEY (JWT)")
        print()
        print("See env.example and AEP_AUTH_SETUP.md for details.")
        return False
    
    # Try to initialize authenticator
    print("3. Initializing authenticator...")
    print("-" * 70)
    
    try:
        from collector import AEPAuthenticator
        authenticator = AEPAuthenticator()
        print(f"  ✅ Authenticator initialized successfully")
        print(f"     Auth mode: {authenticator.auth_mode}")
    except Exception as e:
        print(f"  ❌ Failed to initialize authenticator: {e}")
        return False
    
    print()
    
    # Try to get a token
    print("4. Obtaining access token...")
    print("-" * 70)
    
    try:
        token = authenticator.get_access_token()
        print(f"  ✅ Access token obtained successfully!")
        print(f"     Token (first 50 chars): {token[:50]}...")
        print(f"     Token length: {len(token)} characters")
        
        if authenticator.auth_mode != "manual":
            print(f"     Expires at: {authenticator.token_expires_at}")
            
            import time
            time_until_expiry = authenticator.token_expires_at - time.time()
            hours = int(time_until_expiry // 3600)
            minutes = int((time_until_expiry % 3600) // 60)
            print(f"     Time until expiry: ~{hours}h {minutes}m")
        
    except Exception as e:
        print(f"  ❌ Failed to obtain access token: {e}")
        print()
        print("Troubleshooting tips:")
        print("  - Verify your credentials in Adobe Developer Console")
        print("  - Check that CLIENT_ID and CLIENT_SECRET are correct")
        print("  - Ensure your credential has the required permissions")
        print("  - For JWT: Verify private key format and content")
        return False
    
    print()
    
    # Test token refresh (for OAuth/JWT)
    if authenticator.auth_mode != "manual":
        print("5. Testing token refresh logic...")
        print("-" * 70)
        
        try:
            # Force token expiry
            authenticator.token_expires_at = 0
            token2 = authenticator.get_access_token()
            
            if token2 and token2 != token:
                print(f"  ✅ Token refresh works correctly")
                print(f"     New token (first 50 chars): {token2[:50]}...")
            else:
                print(f"  ⚠️  Token refresh returned same token (might be cached)")
            
        except Exception as e:
            print(f"  ❌ Token refresh failed: {e}")
            return False
        
        print()
    
    # Summary
    print("=" * 70)
    print("✅ Authentication test PASSED!")
    print("=" * 70)
    print()
    print("Your authentication is configured correctly.")
    print("You can now start the collector with:")
    print("  podman compose up -d --build")
    print("  # or")
    print("  docker compose up -d --build")
    print()
    
    return True


if __name__ == "__main__":
    # Try to load .env file if python-dotenv is available
    try:
        from dotenv import load_dotenv
        load_dotenv()
        print("📁 Loaded .env file")
        print()
    except ImportError:
        print("⚠️  python-dotenv not installed, using system environment only")
        print("   Install with: pip install python-dotenv")
        print()
    
    success = test_authentication()
    sys.exit(0 if success else 1)

