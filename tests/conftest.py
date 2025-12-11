import pytest
from script.deploy_dscengine import deploy_dscengine
from moccasin.config import get_active_network
from eth_account import Account
from eth_utils import to_wei
import boa

BALANCE = to_wei(10, "ether")
COLLATERAL_AMT = to_wei(10, "ether")
RANDOM_DSC_MINT_AMT = to_wei(1, "ether")

#-----------------------------------------------------
#                    Session
#-----------------------------------------------------

@pytest.fixture(scope="session")
def active_network():
    return get_active_network()

@pytest.fixture(scope="session")
def weth(active_network):
    return active_network.manifest_named("weth")

@pytest.fixture(scope="session")
def wbtc(active_network):
    return active_network.manifest_named("wbtc")

@pytest.fixture(scope="session")
def eth_usd(active_network):
    return active_network.manifest_named("eth_usd_price_feed")

@pytest.fixture(scope="session")
def btc_usd(active_network):
    return active_network.manifest_named("btc_usd_price_feed")

#-----------------------------------------------------
#                    Function
#-----------------------------------------------------
@pytest.fixture(scope="function")
def dsc(active_network):
    return active_network.manifest_named("decentralized_stable_coin")

@pytest.fixture(scope="function")
def dsc_engine(dsc, weth, wbtc, eth_usd, btc_usd):
    return deploy_dscengine(dsc)

@pytest.fixture(scope="function")
def some_user(weth, wbtc):
    entropy = 15
    new_account = Account.create(entropy)
    boa.env.set_balance(new_account.address, BALANCE)
    with boa.env.prank(new_account.address):
        weth.mock_mint()
        wbtc.mock_mint()

    return new_account.address

@pytest.fixture(scope="function")
def liquidated(weth, wbtc):
    entropy = 44
    new_account = Account.create(entropy)
    boa.env.set_balance(new_account.address, BALANCE)
    with boa.env.prank(new_account.address):
        weth.mock_mint()
        wbtc.mock_mint()

    return new_account.address

@pytest.fixture(scope="function")
def deposit_weth_and_minted_dsce(some_user, weth, dsc_engine):
    with boa.env.prank(some_user):
        weth.approve(dsc_engine, COLLATERAL_AMT)
        dsc_engine.deposit_and_mint_dsc(weth, COLLATERAL_AMT, RANDOM_DSC_MINT_AMT)

    return dsc_engine

@pytest.fixture(scope="function")
def deposit_wbtc_and_minted_dsce(some_user, wbtc, dsc_engine):
    with boa.env.prank(some_user):
        wbtc.approve(dsc_engine, COLLATERAL_AMT)
        dsc_engine.deposit_and_mint_dsc(wbtc, COLLATERAL_AMT, RANDOM_DSC_MINT_AMT)

    return dsc_engine