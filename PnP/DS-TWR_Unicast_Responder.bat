set portResponder=COM36
set nbMeas=1000
set file=CH9_TRA2_RxC_RS3_vs_IS1_cal_Run3

@title UWB - Unicast Responder on %portResponder%
cls
python -u DS-TWR_Unicast_Responser.py r %portResponder% notime noplot | perl viki.pl
REM python -u ../3D_AoA_GUI/script/DS-TWR_Unicast.py r %portResponder% notime noplot | perl viki.pl
REM python -u ../3D_AoA_GUI/script/DS-TWR_Unicast.py r %portResponder% %nbMeas% notime noplot %file% > %file%.log
REM python -u DS-TWR_Unicast_SR200T_S3.py r %portResponder% %nbMeas% notime noplot %file% > %file%.log
REM perl viki.pl -input=%file%.log -rangedata=%file%.csv 
REM REM -rframe=%file%_RFRAME.csv -decode=%file%_decod.txt -nostat
REM move %file%*.* Responder/%file%
REM pause
REM exit