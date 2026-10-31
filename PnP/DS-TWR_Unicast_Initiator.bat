set portInitiator=COM10
set nbMeas=%1
set binPath=%2

@title UWB - Unicast Initiator on %portInitiator%
cls
python -u DS-TWR_Unicast_Initiator.py i %portInitiator% notime noplot | perl viki.pl
REM python -u DS-TWR_Unicast.py i %port% %nbMeas% nocirplot %binPath% 2> nul | perl viki.pl -logcat=pyscript_Unicast_init.log -decode=decoded_Unicast_init.txt -rangedata=rangedata_Unicast_init.csv -rframe=rframe_Unicast_init.csv -nostat
pause