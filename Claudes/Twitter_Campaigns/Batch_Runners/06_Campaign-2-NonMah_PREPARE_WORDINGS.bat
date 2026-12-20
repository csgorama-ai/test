@echo off
title Twitter Campaigns - Campaign-2-NonMah - Prepare wordings in advance (HeyRoute, then NVIDIA)
cd /d E:\Claudes\Twitter_Campaigns\Python_Scripts
echo =============================================
echo   Preparing tweet wordings in advance with
echo   HeyRoute, then NVIDIA keys, so the
echo   05 batch file posts without waiting for AI
echo =============================================
python -u prepare_wordings.py --campaign internsafar_cascade_to_colleges
echo.
echo Script finished. This window closes in 2 minutes.
ping -n 121 127.0.0.1 >nul
