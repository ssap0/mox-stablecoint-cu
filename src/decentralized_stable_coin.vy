# pragma version 0.4.3
"""
@license MIT 
@title Decentralized Stable Coin
@author ...
@notice Follows the erc20 standard of stable coin
"""

#-----------------------------------------------------
#                       Imports
#-----------------------------------------------------
from snekmate.tokens import erc20
from snekmate.auth import ownable
from interfaces import i_decentralized_stablecoin as idsc

implements: idsc
initializes: ownable
initializes: erc20[ownable := ownable]

#-----------------------------------------------------
#                       State
#-----------------------------------------------------
NAME: constant(String[25]) = "Decentralized stable coin"
SYMBOL: constant(String[5]) = "DSC"
DECIMALS: constant(uint8) = 18
EIP712_VERSION: constant(String[20]) = "1"

exports: (
    erc20.IERC20,
    erc20.burn_from,
    erc20.mint,
    erc20.set_minter,
    ownable.owner,
    ownable.transfer_ownership
)

#-----------------------------------------------------
#                       Functions
#-----------------------------------------------------
@deploy
def __init__():
    ownable.__init__()
    erc20.__init__(NAME, SYMBOL, DECIMALS, NAME, EIP712_VERSION)
