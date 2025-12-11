# pragma version 0.4.3
"""
@license MIT 
@title DSC Engine
@author ...
@notice 
    Collateral: Exogenous (WEth, WBTC)
    Stability: Decentralized (Algorithmic)
    Value: Anchored (Pegged to USD)
    Collateral Type: Crypto
"""

from interfaces import i_decentralized_stablecoin as idsc
from interfaces import AggregatorV3Interface
from ethereum.ercs import IERC20

#-----------------------------------------------------
#                       State
#-----------------------------------------------------

DSC: public(immutable(idsc))
COLLATERAL_ADDRESS: public(immutable(address[2]))
ADDITIONAL_FEED_PRECISION: public(constant(uint256)) = 1 * (10 ** 10)
PRECISION: public(constant(uint256)) = 1 * (10 ** 18)
LIQUIDATION_THRESHOLD: public(constant(uint256)) = 50
LIQUIDATION_PRECISION: public(constant(uint256)) = 100
LIQUIDATION_BONUS: public(constant(uint256)) = 10
MIN_HEALTH_FACTOR: public(constant(uint256)) = 1 * (10 ** 18)

token_to_pricefeed: public(HashMap[address, address])
user_to_token_to_amount_deposited: public(HashMap[address, HashMap[address, uint256]])
user_to_dsc_minted: public(HashMap[address, uint256])

#-----------------------------------------------------
#                       Events
#-----------------------------------------------------
event CollateralDeposited:
    user: indexed(address)
    amount: indexed(uint256)

event CollateralRedeemed:
    token: indexed(address)
    amount: indexed(uint256)
    _from: address
    _to: address


#-----------------------------------------------------
#              External Functions
#-----------------------------------------------------
@deploy
def __init__(
    token_addresses: address[2],
    price_feed: address[2],
    dsc_address: address
):
    """
    We have 2 collateral types Eth and BTC
    """
    DSC = idsc(dsc_address)
    COLLATERAL_ADDRESS = token_addresses
    self.token_to_pricefeed[COLLATERAL_ADDRESS[0]] = price_feed[0]
    self.token_to_pricefeed[COLLATERAL_ADDRESS[1]] = price_feed[1]

@external
def deposit_collateral(collateral_address: address, amount: uint256):
    '''
    @notice the function to deposit collateral
    @param collateral_address the address of the collateral to deposit
    @param amount the amount for it
    '''
    self._deposit_collateral(collateral_address, amount)

@external
def mint_dsc(amount: uint256):
    '''
    @notice the function to mint the dsc
    @param amount the amount of dsc to mint
    '''
    self._mint_dsc(amount)

@external
def deposit_and_mint_dsc(collateral_address: address, amount_collateral: uint256, amount_dsc: uint256):
    '''
    @notice the function to do a hybrid of depositing collateral and minting dsc
    @param collateral_address the address of the collateral to deposit
    @param amount_collateral the amount of collateral to deposit
    @param amount_dsc the amount of dsc to mint
    '''
    self._deposit_collateral(collateral_address, amount_collateral)
    self._mint_dsc(amount_dsc)

@external
def redeem_collateral(collateral_address: address, amount: uint256):
    '''
    @notice the function for withdrawing collateral
    @param collateral_address the address of the collateral to withdraw
    @param amount the amount of collateral to withdraw
    '''
    self._redeem_collateral(collateral_address, amount, msg.sender, msg.sender)
    self._revert_if_health_factor_broken(msg.sender)
    
@external
def redeem_for_dsc(collateral_address: address, amount_collateral: uint256, amount_dsc: uint256):
    '''
    @notice the hybrid function for withdrawing collateral and burning dsc to maintain health
    @param collateral_address the address of the collateral to withdraw
    @param amount_collateral the amount of collateral to withdraw
    @param amount_dsc the amount of dsc to burn
    '''
    self._burn_dsc(amount_dsc, msg.sender, msg.sender)
    self._redeem_collateral(collateral_address, amount_collateral, msg.sender, msg.sender)
    self._revert_if_health_factor_broken(msg.sender)

@external
def burn_dsc(amount: uint256):
    '''
    @notice function to burn dsc when not needed
    @param amount the amount of dsc to burn
    '''
    self._burn_dsc(amount, msg.sender, msg.sender)
    self._revert_if_health_factor_broken(msg.sender)

@external
def liquidate(collateral_address: address, liquidate: address, debt_cover: uint256):
    '''
    @notice function to liquidate the address with a provided debt
    @param collateral_address the address of the collateral to receive if liquidate successfully
    @param liquidate the address to liquidate, where health could be low
    @param debt_cover the amount of dsc to cover for liquidating

    1. Check if can be liquidated, i.e. health factor is bad
    2. Cover the debt by burning own DSC but reducing their DSC minted
    3. Instead, take their collateral
    '''
    assert debt_cover > 0, "DSCEngine: Needs More than Zero"
    start_health_factor: uint256 = self._health_factor(liquidate)
    assert start_health_factor < MIN_HEALTH_FACTOR, "DSCEngine: Health is good"
    
    collateral_from_debt: uint256 = self._get_token_amount_from_usd(collateral_address, debt_cover)
    bonus_collateral: uint256 = collateral_from_debt * LIQUIDATION_BONUS // LIQUIDATION_PRECISION
    collateral_from_debt += bonus_collateral
    self._redeem_collateral(collateral_address, collateral_from_debt, liquidate, msg.sender)

    #burn
    self._burn_dsc(debt_cover, liquidate, msg.sender)

    end_health_factor: uint256 = self._health_factor(liquidate)
    assert end_health_factor > start_health_factor, "DSCEngine: Health factor did not improve"
    self._revert_if_health_factor_broken(msg.sender)
#-----------------------------------------------------
#              Internal Functions
#-----------------------------------------------------
@internal
def _deposit_collateral(collateral_address: address, amount: uint256):
    assert amount > 0, "DSCEngine: Needs More than Zero"
    assert self.token_to_pricefeed[collateral_address] != empty(address), "DSCEngine: Token not supported"

    self.user_to_token_to_amount_deposited[msg.sender][collateral_address] += amount
    log CollateralDeposited(user=msg.sender, amount=amount)
    
    success: bool = extcall IERC20(collateral_address).transferFrom(msg.sender, self, amount)
    assert success, "DSCEngine: Transfer failed"

@internal
def _mint_dsc(dsc_to_mint: uint256):
    assert dsc_to_mint > 0, "DSCEngine: Needs More than Zero"
    self.user_to_dsc_minted[msg.sender] += dsc_to_mint
    self._revert_if_health_factor_broken(msg.sender)
    extcall DSC.mint(msg.sender, dsc_to_mint)

@internal
def _revert_if_health_factor_broken(user: address):
    user_healh_factor: uint256 = self._health_factor(user)
    assert user_healh_factor >= MIN_HEALTH_FACTOR, "DSCEngine: Health Factor Broken"

@internal
@view
def _get_usd_value(token: address, amount: uint256) -> uint256:
    price_feed: AggregatorV3Interface = AggregatorV3Interface(self.token_to_pricefeed[token]) 
    price: int256 = staticcall price_feed.latestAnswer()
    return (convert(price, uint256) * ADDITIONAL_FEED_PRECISION * amount) // PRECISION

@internal
@view
def _get_token_amount_from_usd(token: address, usd_amount_in_wei: uint256) -> uint256:
    price_feed: AggregatorV3Interface = AggregatorV3Interface(self.token_to_pricefeed[token]) 
    price: int256 = staticcall price_feed.latestAnswer()
    return (usd_amount_in_wei * PRECISION) // (convert(price, uint256) * ADDITIONAL_FEED_PRECISION)

@internal
def _get_account_collateral_value(user: address) -> uint256:
    """@notice returns the total Collateral Value deposited """
    total_value_usd: uint256 = 0
    for token: address in COLLATERAL_ADDRESS:
        amount: uint256 = self.user_to_token_to_amount_deposited[user][token]
        total_value_usd += self._get_usd_value(token, amount)

    return total_value_usd

@internal
def _get_account_info(user: address) -> (uint256, uint256):
    """@notice returns the total DSC minted, and total collateral deposited """
    total_dsc_minted: uint256 = self.user_to_dsc_minted[user]
    collateral_value: uint256 = self._get_account_collateral_value(user)
    return (total_dsc_minted, collateral_value)
    
@internal
def _calculate_health_factor(dsc_minted: uint256, collateral_value: uint256) -> uint256:
    if dsc_minted == 0:
        return max_value(uint256)

    adjusted_collateral: uint256 = (collateral_value * LIQUIDATION_THRESHOLD) // LIQUIDATION_PRECISION
    return (adjusted_collateral * PRECISION) // dsc_minted

@internal
def _health_factor(user: address) -> uint256:
    total_dsc_minted: uint256 = 0
    total_collateral_value: uint256 = 0
    total_dsc_minted, total_collateral_value = self._get_account_info(user)
    return self._calculate_health_factor(total_dsc_minted, total_collateral_value)

@internal
def _redeem_collateral(token_collateral: address, amount: uint256, _from: address, _to: address):
    self.user_to_token_to_amount_deposited[_from][token_collateral] -= amount
    log CollateralRedeemed(token=token_collateral, amount=amount,
                            _from=_from, _to= _to)

    success: bool = extcall IERC20(token_collateral).transfer(_to, amount)
    assert success, "DSCEngine: Transfer failed"

@internal
def _burn_dsc(amount: uint256, on_behalf_of: address, dsc_from: address):
    self.user_to_dsc_minted[on_behalf_of] -= amount
    extcall DSC.burn_from(dsc_from, amount)
    
    
