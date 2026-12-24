#!/usr/local/bin/python3.7
# importing modules
import pandas as pd
import numpy as np
from subprocess import Popen, PIPE
import subprocess
import glob 
import os

### its used to color the text 
class bcolors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    
'''
### MPCORB.DAT
### https://minorplanetcenter.net//iau/info/MPOrbitFormat.html
'''

#############
#--remove previous MPC data 
#############

# The place to store MPCORB file
file_mpcorb = 'MPCORB.DAT'
pwd = os.getcwd()+'/'
file_list = glob.glob( pwd+r'*')

matching = [s for s in file_list if file_mpcorb in s]
print (" Search result: ", matching ,'\n')

if len(matching) != 0 :
    print ('Remove previous MPC data.....')
    if subprocess.call('rm '+matching[0] , shell=True, stdout=PIPE) == 0 :
        print('Command Success Execute !! \n')
        print('-----------------------------------------------------------')
    else:
        print('Oops, something wrong ..... \n')
        
#############
#--download the latest MPC data 
#############
url_str = 'wget -P '+pwd+ ' https://www.minorplanetcenter.net/iau/MPCORB/MPCORB.DAT.gz'
print (url_str)

cmd = subprocess.call( url_str , shell=True, stdout=PIPE)
if cmd == 0:
    print ('#\n# Command Success Execute !! \n#')
    print ('gunzip MPCORB.DAT.gz ......')

    cmd = subprocess.Popen('gunzip '+pwd+'MPCORB.DAT.gz', shell=True, stdout=PIPE)
    for line in cmd.stdout.readlines(): 
        print (str(line).strip("'b'") )
        
    print ( bcolors.HEADER +'\nList all file in MPC folder:')
    cmd = subprocess.Popen('ls '+pwd , shell=True, stdout=PIPE)
    for line in cmd.stdout.readlines():   
        name = str(line).strip("b'")
        print ( name[:name.find("\n")-1] +'\n') 
else:
    print('Oops, something wrong ..... \n')
    
##############
# check the number of the orbit types :
##############

# MPCORB file
file_mpcorb = 'MPCORB.DAT'

# flag for the header
header = 'YES'

# a list for orbit data
orbit = []

# opening MPCORB file
fh = open ( pwd + file_mpcorb, 'r')

num = 0
for line in fh:
    num += 1
    # if we find a line starting with '-----', it is the end of the header.
    if (line[0:5] == '-----'):
        header = 'NO'
        
    # we skip the line starting with '-----'.
    if ( (header == 'YES') or (line[0:5] == '-----') ):
        continue
        
    # we stop analysing the data when reaching to an empty line.
    # after the empty line, we have data for un-numbered asteroids.
    # we focus on numbered asteroids only.
    if ( (header == 'NO') and (line == '\n') ):
        print (bcolors.OKCYAN + 'An empty line =',num)
        print ('The number of objects read = %d\n' % (num-44) )
        continue
        
        
    # designation in packed form
    desig = line[0:7]
    
    # absolute magnitude
    absmag = (line[8:13])
    
    # slope parameter
    slope = (line[14:19])
    
    # epoch
    epoch = line[20:25]
    
    # mean anomaly
    M = float(line[26:35])
    
    # argument of perihelion
    peri = float(line[37:46])
    
    # longitude of ascending node
    node = float(line[48:57])
    
    # inclination
    i = float(line[59:68])
    
    # eccentricity
    e = float(line[70:79])
    
    # daily motion
    n = float(line[80:91])
    
    # semimajor axis
    a = float(line[92:103])
    
    # uncertainty parameter
    u = line[105:106]
    
    # reference
    ref = line[107:116]
    
    # number of observations
    nobs = (line[117:122])
    
    # number of oppositions
    nopp = float(line[123:126])
    
    # rms residual
    #residual = float(line[137:141])
    
    # coarse indicator of perturbers
    coase = line[142:145]
    
    # precise indicator of perturbers
    precise = line[146:149]
    
    # computer
    computer = line[150:160]
    
    # 4-hexdigit flags
    flag = line[161:165]
    #flag = int(line[161:165], 16)
    
    # readable designation
    name = line[166:194]
    name = name.strip ()
    
    # date of last observation
    lastobs = line[194:202]
    
    record = (name, a, e, i, node, peri, M, epoch, nobs, nopp, lastobs, absmag, slope, flag)
    
    orbit.append (record)
    
# closing MPCORB file
fh.close ()
    
# number of objects found in MPCORB file
print ("#\n# The number of objects read from MPCORB = %d\n#" % len (orbit) )


# now construct a beautiful table
table = pd.DataFrame(orbit , columns=['name text primary key', 'a real', 'e real', 'i real'
                                , 'node real', 'peri real', 'M real', 'epoch text'
                                , 'nobs integer', 'nopp integer',  'lastobs text'
                                , 'absmag real', 'slope real', 'flag'])

# Hilda asteroids
ast_a = table['a real'][(table['flag'] == '0008') ]
print(' - Number of Hilda asteroids = %d ' % len(ast_a) )
# Jupiter Trojan asteroids
ast_a = table['a real'][(table['flag'] == '0009') ]
print(' - Number of Jupiter Trojan asterodis = %d '% len(ast_a) + bcolors.ENDC )

